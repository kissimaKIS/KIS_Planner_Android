# Generated manually to fix Android schema without access to full environment

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0001_initial'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='profiltechnicien',
            name='user',
        ),
        migrations.AddField(
            model_name='profiltechnicien',
            name='nom',
            field=models.CharField(default='Inconnu', max_length=100, verbose_name='Nom'),
        ),
        migrations.AddField(
            model_name='profiltechnicien',
            name='prenom',
            field=models.CharField(blank=True, default='', max_length=100, verbose_name='Prénom'),
        ),
    ]
