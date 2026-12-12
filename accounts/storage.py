import mimetypes

from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible


@deconstructible
class DatabaseMediaStorage(Storage):
    """Store uploaded media files in PostgreSQL via StoredMediaFile."""

    def _open(self, name, mode='rb'):
        from .models import StoredMediaFile

        media_file = StoredMediaFile.objects.filter(name=name).first()
        if media_file is None:
            raise FileNotFoundError(f'Media file not found: {name}')
        return ContentFile(bytes(media_file.data), name=name)

    def _save(self, name, content):
        from .models import StoredMediaFile

        raw_bytes = content.read()
        if isinstance(raw_bytes, str):
            raw_bytes = raw_bytes.encode('utf-8')
        content_type = getattr(content, 'content_type', '') or (
            mimetypes.guess_type(name)[0] or 'application/octet-stream'
        )
        StoredMediaFile.objects.update_or_create(
            name=name,
            defaults={
                'content_type': content_type,
                'data': raw_bytes,
                'size': len(raw_bytes),
            },
        )
        return name

    def delete(self, name):
        from .models import StoredMediaFile

        if name:
            StoredMediaFile.objects.filter(name=name).delete()

    def exists(self, name):
        from .models import StoredMediaFile

        return StoredMediaFile.objects.filter(name=name).exists()

    def size(self, name):
        from .models import StoredMediaFile

        media_file = StoredMediaFile.objects.filter(name=name).values('size').first()
        if media_file is None:
            raise FileNotFoundError(f'Media file not found: {name}')
        return media_file['size']

    def url(self, name):
        from django.conf import settings

        clean_name = name.lstrip('/')
        return f'{settings.MEDIA_URL}{clean_name}'
