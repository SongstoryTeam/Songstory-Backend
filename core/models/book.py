from django.contrib.auth.models import User
from django.db import models
from django.db.models import Case, Count, IntegerField, Q, Value, When
from django.urls import reverse

from core.services.normalize import (
    clean_cover_url,
    clean_description,
    clean_isbn,
    clean_person_name,
    clean_title,
    clean_year,
)
from core import genre_copy, limits
from core.text import name_key, search_form, search_terms
from core.utils.slugs import generate_unique_slug


class Genre(models.Model):
    name = models.CharField("Назва", max_length=limits.GENRE_NAME_MAX_LENGTH, unique=True)
    slug = models.SlugField(unique=True, blank=True)
    seo_title = models.CharField(
        "SEO-заголовок",
        max_length=limits.TEXT_MAX_LENGTH,
        blank=True,
        help_text="Заголовок сторінки жанру, напр. «Музика для читання фентезі». Якщо порожньо, береться типовий.",
    )
    intro = models.TextField(
        "Вступний текст",
        blank=True,
        help_text="Кілька речень про музику для цього жанру. Унікальний текст допомагає сторінці в пошуку.",
    )

    class Meta:
        ordering = ["name"]
        verbose_name = "Жанр"
        verbose_name_plural = "Жанри"

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            self.slug = generate_unique_slug(Genre, self.name, self)
        super().save(*args, **kwargs)

    def get_absolute_url(self) -> str:
        # У режимі перегляду пропозицій правок жанр може бути «відв'язаним» і без slug.
        return reverse("core:genre_detail", kwargs={"slug": self.slug}) if self.slug else ""

    @property
    def page_title(self) -> str:
        """Заголовок сторінки жанру: з адмінки, інакше готовий з genre_copy, інакше типовий."""
        if self.seo_title:
            return self.seo_title
        prepared = genre_copy.copy_for(self.name)
        if prepared:
            return f"Музика для читання {prepared.phrase}"
        return f"Музика до книг жанру «{self.name}»"

    @property
    def intro_text(self) -> str:
        if self.intro:
            return self.intro
        prepared = genre_copy.copy_for(self.name)
        return prepared.intro if prepared else genre_copy.GENERIC_INTRO.format(name=self.name)


class Author(models.Model):
    name = models.CharField("Ім'я", max_length=limits.TEXT_MAX_LENGTH, unique=True)
    slug = models.SlugField(unique=True, blank=True)
    name_key = models.CharField(max_length=limits.TEXT_MAX_LENGTH, editable=False, default="", db_index=True)
    photo_url = models.URLField("Фото", max_length=limits.URL_MAX_LENGTH, blank=True)
    bio = models.TextField("Біографія", blank=True, max_length=limits.AUTHOR_BIO_MAX_LENGTH)

    class Meta:
        ordering = ["name"]
        verbose_name = "Автор"
        verbose_name_plural = "Автори"

    def __str__(self) -> str:
        return self.name

    def get_absolute_url(self) -> str:
        return reverse("core:author_detail", kwargs={"slug": self.slug}) if self.slug else ""

    def can_edit(self, user) -> bool:
        if not user.is_authenticated:
            return False
        return user.is_staff or self.books.filter(verified_author=user).exists()

    def save(self, *args, **kwargs) -> None:
        self.name = clean_person_name(self.name)
        self.name_key = name_key(self.name)
        if not self.slug:
            self.slug = generate_unique_slug(Author, self.name, self)
        update_fields = kwargs.get("update_fields")
        if update_fields is not None and "name" in update_fields:
            kwargs["update_fields"] = {*update_fields, "name_key"}
        super().save(*args, **kwargs)
        for book in self.books.all():
            book.save(update_fields=["search_key"])


def listing_condition(user, prefix: str = "") -> Q:
    condition = Q(**{f"{prefix}is_approved": True})
    if user.is_authenticated:
        condition |= Q(**{f"{prefix}creator": user})
    return condition


class BookQuerySet(models.QuerySet):
    def visible_to(self, user) -> "BookQuerySet":
        if user.is_authenticated and user.is_staff:
            return self
        return self.filter(listing_condition(user))

    def listed_for(self, user) -> "BookQuerySet":
        return self.filter(listing_condition(user))

    def search(self, query: str) -> "BookQuerySet":
        terms = search_terms(query)
        if not terms:
            return self.none()
        queryset = self
        for term in terms:
            queryset = queryset.filter(search_key__contains=term)
        phrase = " ".join(terms)
        return queryset.annotate(
            match_rank=Case(
                When(title_key=phrase, then=Value(0)),
                When(title_key__startswith=phrase, then=Value(1)),
                default=Value(2),
                output_field=IntegerField(),
            )
        ).order_by("match_rank", "-created_at", "-pk")

    def with_recommendation_count(self) -> "BookQuerySet":
        return self.annotate(
            recommendations_total=Count("recommendations", distinct=True),
            tracks_total=Count("recommendations__track", distinct=True),
        )


class Book(models.Model):
    title = models.CharField("Назва", max_length=limits.TEXT_MAX_LENGTH)
    description = models.TextField("Опис", blank=True)
    slug = models.SlugField(unique=True, blank=True)
    author = models.ForeignKey(
        Author, on_delete=models.SET_NULL, null=True, blank=True, related_name="books", verbose_name="Автор"
    )
    genre = models.ForeignKey(
        Genre, on_delete=models.SET_NULL, null=True, blank=True, related_name="books", verbose_name="Жанр"
    )
    year = models.PositiveSmallIntegerField("Рік", null=True, blank=True)
    cover_url = models.URLField("Посилання на обкладинку", blank=True, max_length=limits.URL_MAX_LENGTH)
    isbn = models.CharField("ISBN", max_length=limits.ISBN_MAX_LENGTH, blank=True)
    google_books_id = models.CharField(max_length=limits.GOOGLE_BOOKS_ID_MAX_LENGTH, unique=True, null=True, blank=True, editable=False)
    creator = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="created_books", verbose_name="Додав"
    )
    verified_author = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="authored_books",
        verbose_name="Підтверджений автор",
    )
    is_approved = models.BooleanField("Схвалено", default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    search_key = models.CharField(max_length=limits.BOOK_SEARCH_KEY_MAX_LENGTH, editable=False, default="")
    title_key = models.CharField(max_length=limits.TEXT_MAX_LENGTH, editable=False, default="", db_index=True)

    objects = BookQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = "Книга"
        verbose_name_plural = "Книги"
        indexes = [models.Index(fields=["is_approved", "-created_at"], name="book_approved_created_idx")]

    def __str__(self) -> str:
        return self.title

    def save(self, *args, **kwargs) -> None:
        self.normalize_fields()
        if not self.slug:
            self.slug = generate_unique_slug(Book, self.title, self)
        self.search_key = self.build_search_key()
        self.title_key = search_form(self.title)[: limits.TEXT_MAX_LENGTH]
        update_fields = kwargs.get("update_fields")
        if update_fields is not None and "title" in update_fields:
            kwargs["update_fields"] = {*update_fields, "search_key", "title_key"}
        super().save(*args, **kwargs)

    def get_absolute_url(self) -> str:
        return reverse("core:book_detail", kwargs={"slug": self.slug})

    def normalize_fields(self) -> None:
        self.title = clean_title(self.title)
        self.description = clean_description(self.description)
        self.cover_url = clean_cover_url(self.cover_url)
        self.isbn = clean_isbn(self.isbn)
        self.year = clean_year(self.year)

    def build_search_key(self) -> str:
        author_name = self.author.name if self.author_id else ""
        return search_form(f"{self.title} {author_name}")[: limits.BOOK_SEARCH_KEY_MAX_LENGTH]

    def is_owned_by(self, user) -> bool:
        return user.is_authenticated and self.creator_id == user.pk

    def is_visible_to(self, user) -> bool:
        if self.is_approved:
            return True
        return user.is_authenticated and (user.is_staff or self.is_owned_by(user))

    def can_manage(self, user) -> bool:
        return user.is_authenticated and (user.is_staff or self.is_owned_by(user))


class Chapter(models.Model):
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="chapters")
    number = models.PositiveIntegerField("Номер")
    title = models.CharField("Назва", max_length=limits.TEXT_MAX_LENGTH, blank=True)

    class Meta:
        ordering = ["number"]
        constraints = [models.UniqueConstraint(fields=["book", "number"], name="unique_chapter_number_per_book")]
        verbose_name = "Розділ"
        verbose_name_plural = "Розділи"

    def __str__(self) -> str:
        return f"{self.book.title}: {self.display_title}"

    def get_absolute_url(self) -> str:
        return reverse("core:chapter_detail", kwargs={"slug": self.book.slug, "number": self.number})

    @property
    def display_title(self) -> str:
        return self.title or f"Розділ {self.number}"
