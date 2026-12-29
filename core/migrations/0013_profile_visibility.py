from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0012_people'),
    ]

    operations = [
        migrations.AddField(
            model_name='userprofile',
            name='visibility',
            field=models.CharField(choices=[('public', 'Видно всім'), ('unlisted', 'Лише за посиланням'), ('private', 'Прихований')], default='public', max_length=20, verbose_name='Видимість профілю'),
        ),
    ]
