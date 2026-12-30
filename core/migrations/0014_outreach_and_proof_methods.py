import core.models.verification
import core.storage
import core.validators
import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0013_profile_visibility'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='authorverification',
            name='method',
            field=models.CharField(choices=[('publisher_email', 'Лист із пошти видавництва'), ('official_page', 'Повідомлення з офіційної сторінки'), ('document', 'Документ, що посвідчує особу')], default='document', max_length=20, verbose_name='Спосіб підтвердження'),
        ),
        migrations.AddField(
            model_name='authorverification',
            name='official_page_url',
            field=models.URLField(blank=True, max_length=500, verbose_name='Повідомлення на офіційній сторінці'),
        ),
        migrations.AddField(
            model_name='authorverification',
            name='publisher_confirmed_at',
            field=models.DateTimeField(blank=True, null=True, verbose_name='Видавництво підтвердило'),
        ),
        migrations.AddField(
            model_name='authorverification',
            name='publisher_email',
            field=models.EmailField(blank=True, max_length=254, verbose_name='Пошта видавництва'),
        ),
        migrations.AddField(
            model_name='authorverification',
            name='verification_code',
            field=models.CharField(blank=True, max_length=20, verbose_name='Код заявки'),
        ),
        migrations.AlterField(
            model_name='authorverification',
            name='proof_authorship',
            field=models.FileField(blank=True, storage=core.storage.get_private_storage, upload_to=core.models.verification.proof_upload_path, validators=[django.core.validators.FileExtensionValidator(['pdf', 'jpg', 'jpeg', 'png']), core.validators.validate_upload_size], verbose_name='Підтвердження авторства'),
        ),
        migrations.AlterField(
            model_name='authorverification',
            name='proof_document',
            field=models.FileField(blank=True, storage=core.storage.get_private_storage, upload_to=core.models.verification.proof_upload_path, validators=[django.core.validators.FileExtensionValidator(['pdf', 'jpg', 'jpeg', 'png']), core.validators.validate_upload_size], verbose_name='Документ, що посвідчує особу'),
        ),
        migrations.CreateModel(
            name='AuthorInvitation',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('token_hash', models.CharField(editable=False, max_length=64, unique=True)),
                ('contact', models.CharField(max_length=255, verbose_name='Куди надсилаємо')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('expires_at', models.DateTimeField()),
                ('accepted_at', models.DateTimeField(blank=True, null=True)),
                ('revoked_at', models.DateTimeField(blank=True, null=True)),
                ('accepted_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='accepted_invitations', to=settings.AUTH_USER_MODEL)),
                ('author', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='invitations', to='core.author', verbose_name='Письменник')),
                ('created_by', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'verbose_name': 'Запрошення письменника',
                'verbose_name_plural': 'Запрошення письменників',
                'ordering': ['-created_at', '-pk'],
            },
        ),
        migrations.CreateModel(
            name='QrCampaign',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('partner', models.CharField(max_length=255, verbose_name='Партнер або носій')),
                ('code', models.CharField(editable=False, max_length=16, unique=True)),
                ('scans', models.PositiveIntegerField(default=0, verbose_name='Сканувань')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('book', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='qr_campaigns', to='core.book', verbose_name='Книга')),
                ('created_by', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'verbose_name': 'QR-кампанія',
                'verbose_name_plural': 'QR-кампанії',
                'ordering': ['-created_at', '-pk'],
            },
        ),
    ]
