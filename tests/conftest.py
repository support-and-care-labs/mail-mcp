#
# Copyright 2025 The Apache Software Foundation
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#

"""Pytest fixtures for mail-mcp tests."""

import pytest
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import HttpWaitStrategy

from mail_mcp.config import Settings
from mail_mcp.storage.elasticsearch import ElasticsearchClient

# Keep this in step with docker-compose.yml. The client in pyproject.toml is
# 9.x and sends a compatibility header to match; an 8.x container answers that
# with media_type_header_exception, so a stale pin here does not fail loudly -
# it silently tests a version we no longer run.
ELASTICSEARCH_IMAGE = "docker.elastic.co/elasticsearch/elasticsearch:9.5.4"
ELASTICSEARCH_VERSION = ELASTICSEARCH_IMAGE.rsplit(":", 1)[1]


class ElasticsearchTestContainer(DockerContainer):
    """
    A single-node Elasticsearch container with security switched off.

    testcontainers ships its own `ElasticSearchContainer`, but that class keeps
    a table of known major versions and raises `ValueError: Unknown
    elasticsearch version given: 9` in its constructor, so it cannot start the
    version we run. The environment it would set for 8.x is all we need, so we
    set it here instead of waiting for the library to learn about 9.x.
    """

    def __init__(self, image: str = ELASTICSEARCH_IMAGE, port: int = 9200) -> None:
        super().__init__(image)
        self.port = port
        self.with_exposed_ports(port)
        self.with_env("transport.host", "127.0.0.1")
        # Inside the container Elasticsearch has to listen on every interface,
        # otherwise the mapped port is unreachable from the host.
        self.with_env("http.host", "0.0.0.0")  # noqa: S104
        self.with_env("discovery.type", "single-node")
        # The readiness probe speaks plain HTTP, and TLS plus authentication
        # would buy a test container nothing.
        self.with_env("xpack.security.enabled", "false")
        self.waiting_for(
            HttpWaitStrategy(port).for_status_code(200).with_startup_timeout(180)
        )

    def get_url(self) -> str:
        return f"http://{self.get_container_host_ip()}:{self.get_exposed_port(self.port)}"


@pytest.fixture(scope="session")
def elasticsearch_container():
    """
    Start an Elasticsearch container for testing.

    Uses Testcontainers to spin up a real Elasticsearch instance.
    The container is shared across all tests in the session for performance.
    """
    container = ElasticsearchTestContainer()
    container.start()

    yield container

    container.stop()


@pytest.fixture(scope="session")
def elasticsearch_url(elasticsearch_container):
    """Get the URL for the test Elasticsearch instance."""
    return elasticsearch_container.get_url()


@pytest.fixture
def test_settings(elasticsearch_url):
    """
    Create test settings that point to the Testcontainers Elasticsearch.

    Each test gets a fresh settings instance.
    """
    return Settings(
        elasticsearch_url=elasticsearch_url,
        elasticsearch_index_prefix="test",
        elasticsearch_timeout=30,
        elasticsearch_max_retries=3,
    )


@pytest.fixture
async def es_client(test_settings):
    """
    Create an Elasticsearch client connected to the test container.

    The client is automatically connected and closed.
    """
    client = ElasticsearchClient(url=test_settings.elasticsearch_url)
    await client.connect()

    yield client

    await client.close()


@pytest.fixture
async def clean_elasticsearch(es_client):
    """
    Clean up Elasticsearch indices before each test.

    Ensures tests start with a clean slate.
    """
    # Get all indices
    if es_client._client:
        indices = await es_client._client.indices.get(index="*")
        # Delete all test indices (both test- and maven- prefixes)
        # NOTE: ElasticsearchClient uses global settings with "maven" prefix
        for index_name in indices.keys():
            if index_name.startswith("test-") or index_name.startswith("maven-"):
                await es_client._client.indices.delete(index=index_name)

    yield

    # Clean up after test as well
    if es_client._client:
        indices = await es_client._client.indices.get(index="*")
        for index_name in indices.keys():
            if index_name.startswith("test-") or index_name.startswith("maven-"):
                await es_client._client.indices.delete(index=index_name)
