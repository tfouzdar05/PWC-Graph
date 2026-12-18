"""Step 6: persistence. Azure Blob (raw docs + graph snapshots) and Cosmos DB (adjacency + vectors,
partition key /hospital_tenant_id). Falls back to .local/ files when Azure env vars are absent."""
import json
import os
from pathlib import Path
from ..config import SETTINGS


class LocalStore:
    def __init__(self):
        self.root = Path(SETTINGS.local_dir); self.root.mkdir(exist_ok=True)

    def put_blob(self, name, data: str):
        p = self.root / "blob" / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(data)

    def upsert_item(self, container, item: dict):
        assert "hospital_tenant_id" in item, "partition key required"
        p = self.root / "cosmos" / container / item["hospital_tenant_id"]; p.mkdir(parents=True, exist_ok=True)
        (p / f"{item['id'].replace('#', '_').replace(':', '_')}.json").write_text(json.dumps(item))


class AzureStore:  # UNTESTED against a live account - verify in Phase 4
    def __init__(self):
        from azure.storage.blob import BlobServiceClient
        from azure.cosmos import CosmosClient, PartitionKey
        self.blob = BlobServiceClient.from_connection_string(os.environ["AZURE_STORAGE_CONNECTION_STRING"])
        db = CosmosClient(os.environ["AZURE_COSMOS_ENDPOINT"], os.environ["AZURE_COSMOS_KEY"]).create_database_if_not_exists("graphrag")
        self._db, self._pk, self._c = db, PartitionKey("/hospital_tenant_id"), {}

    def put_blob(self, name, data: str):
        self.blob.get_blob_client("graphrag", name).upload_blob(data, overwrite=True)

    def upsert_item(self, container, item: dict):
        if container not in self._c:
            self._c[container] = self._db.create_container_if_not_exists(container, partition_key=self._pk)
        self._c[container].upsert_item(item)


def get_store():
    return AzureStore() if os.getenv("AZURE_COSMOS_ENDPOINT") and os.getenv("AZURE_STORAGE_CONNECTION_STRING") else LocalStore()
