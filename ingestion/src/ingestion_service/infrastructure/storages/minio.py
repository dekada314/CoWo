from typing import AsyncIterator, BinaryIO
from urllib.parse import urlsplit
from uuid import uuid4

from ingestion_service.application.storage.file_storage import (
    FileMetadata,
    FileStorage,
    PresignedUpload,
    StoredFile,
)
from ingestion_service.core.settings import MinioSettings


class MinioFileStorage(FileStorage):
    def __init__(self, client, config: MinioSettings) -> None:
        self._client = client
        self._config = config
        self._bucket = config.bucket

    async def upload(
        self,
        data: bytes,
        filename: str,
        content_type: str = "application/octet-stream",
        prefix: str = "",
    ) -> StoredFile:
        key = self._build_key(filename, prefix)
        await self._client.put_object(
            Bucket=self._bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )
        return StoredFile(
            key=key,
            bucket=self._bucket,
            size=len(data),
            content_type=content_type,
        )

    async def upload_file(
        self,
        file: BinaryIO,
        filename: str,
        size: int,
        content_type: str = "application/octet-stream",
        prefix: str = "",
    ) -> StoredFile:
        key = self._build_key(filename, prefix)
        await self._client.upload_fileobj(
            file,
            self._bucket,
            key,
            ExtraArgs={"ContentType": content_type},
        )
        return StoredFile(
            key=key,
            bucket=self._bucket,
            size=size,
            content_type=content_type,
        )

    async def download(self, key: str) -> bytes:
        response = await self._client.get_object(Bucket=self._bucket, Key=key)
        async with response["Body"] as stream:
            return await stream.read()

    async def stream(
        self,
        key: str,
        chunk_size: int = 64 * 1024,
    ) -> AsyncIterator[bytes]:
        response = await self._client.get_object(Bucket=self._bucket, Key=key)
        async with response["Body"] as stream:
            reader = getattr(stream, "content", stream)
            while True:
                chunk = await reader.read(chunk_size)
                if not chunk:
                    break
                yield chunk

    async def delete(self, key: str) -> None:
        await self._client.delete_object(Bucket=self._bucket, Key=key)

    async def exists(self, key: str) -> bool:
        try:
            await self._client.head_object(Bucket=self._bucket, Key=key)
            return True
        except self._client.exceptions.ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in (
                "404",
                "NoSuchKey",
            ):
                return False
            raise

    async def get_metadata(self, key: str) -> FileMetadata:
        response = await self._client.head_object(Bucket=self._bucket, Key=key)
        return FileMetadata(
            key=key,
            size=response["ContentLength"],
            content_type=response.get(
                "ContentType", "application/octet-stream"
            ),
            etag=response.get("ETag", "").strip('"'),
            last_modified=response.get("LastModified"),
            metadata=response.get("Metadata", {}),
        )

    async def list_files(self, prefix: str = "") -> list[FileMetadata]:
        result: list[FileMetadata] = []
        paginator = self._client.get_paginator("list_objects_v2")
        async for page in paginator.paginate(
            Bucket=self._bucket, Prefix=prefix
        ):
            for obj in page.get("Contents", []):
                result.append(
                    FileMetadata(
                        key=obj["Key"],
                        size=obj["Size"],
                        content_type="",
                        etag=obj.get("ETag", "").strip('"'),
                        last_modified=obj.get("LastModified"),
                    )
                )
        return result

    async def get_presigned_url(self, key: str, expires_in: int = 3600) -> str:
        return await self._client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self._bucket, "Key": key},
            ExpiresIn=expires_in,
        )

    async def copy(self, source_key: str, destination_key: str) -> None:
        await self._client.copy_object(
            Bucket=self._bucket,
            CopySource={"Bucket": self._bucket, "Key": source_key},
            Key=destination_key,
        )

    async def create_upload(
        self,
        filename: str,
        content_type: str,
        checksum: str,
        size: int,
        expires_in: int,
    ) -> PresignedUpload:
        key = self._build_key(filename, "originals")
        url = await self._client.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": self._bucket,
                "Key": key,
                "ContentType": content_type,
                "ContentLength": size,
                "Metadata": {"sha256": checksum},
            },
            ExpiresIn=expires_in,
        )
        parsed = urlsplit(url)
        proxy_url = f"{self._config.presigned_proxy_prefix}{parsed.path}"
        if parsed.query:
            proxy_url += f"?{parsed.query}"
        return PresignedUpload(
            key=key,
            url=proxy_url,
            headers={
                "Content-Type": content_type,
                "x-amz-meta-sha256": checksum,
            },
        )

    @staticmethod
    def _build_key(filename: str, prefix: str) -> str:
        normalized = filename.replace(" ", "_")
        key = f"{uuid4()}_{normalized}"
        return f"{prefix}/{key}" if prefix else key
