import os
import unittest
from unittest import mock

import httpx2
import orjson

from sealbook.discovery import embeddings
from sealbook.ledger.contracts import Route
from sealbook.runs import routes
from sealbook.settings import Config


def served_by(provider, seen):
    def handle(request):
        seen.append(orjson.loads(request.content))
        return httpx2.Response(
            200,
            json={
                "model": "m",
                "provider": provider,
                "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
                "data": [{"embedding": [1.0] + [0.0] * 767}],
            },
        )

    return httpx2.MockTransport(handle)


class ZdrPinTest(unittest.IsolatedAsyncioTestCase):
    """ROUTE_CLOUD_ZDR_PROVIDERS narrows cloud-zdr to named providers, checked twice."""

    def setUp(self):
        self.enterContext(mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": "k"}))

    def pin(self, *slugs):
        self.enterContext(
            mock.patch.object(Config, "ROUTE_CLOUD_ZDR_PROVIDERS", list(slugs))
        )

    async def chat(self, provider, route=Route.CLOUD_ZDR):
        seen = []
        served = await routes.chat(route, {"model": "m"}, served_by(provider, seen))
        return served, seen[0]

    async def test_unpinned_sends_zdr_only(self):
        served, body = await self.chat("Anyone")
        self.assertEqual(body["provider"], {"zdr": True})
        self.assertEqual(served.provider, "Anyone")

    async def test_openrouter_calls_name_the_app(self):
        headers = []

        def handle(request):
            headers.append(request.headers)
            return served_by("Anyone", []).handler(request)

        await routes.chat(Route.CLOUD_ZDR, {"model": "m"}, httpx2.MockTransport(handle))
        self.assertEqual(headers[0]["x-title"], "Sealbook")
        self.assertEqual(headers[0]["http-referer"], "https://sealbook.org")
        self.assertEqual(
            routes.bearer("k", "http://localhost:11434"), {"Authorization": "Bearer k"}
        )

    async def test_pinned_display_name_matches_slug(self):
        self.pin("deepinfra/turbo", "google-ai-studio")
        for name in ("DeepInfra", "Google AI Studio"):
            served, body = await self.chat(name)
            self.assertEqual(
                body["provider"],
                {"zdr": True, "only": ["deepinfra/turbo", "google-ai-studio"]},
            )
            self.assertEqual(served.provider, name)

    async def test_other_provider_fails_the_call(self):
        self.pin("deepinfra")
        with self.assertRaisesRegex(routes.RouteError, "served by Together"):
            await self.chat("Together")
        # A display name that only shares a prefix with the slug does not pass.
        self.pin("google-vertex")
        with self.assertRaisesRegex(routes.RouteError, "not a pinned provider"):
            await self.chat("Google")

    async def test_pin_leaves_the_plain_cloud_route_alone(self):
        self.pin("deepinfra")
        served, body = await self.chat("Together", route=Route.CLOUD)
        self.assertNotIn("provider", body)

    async def test_embeddings_send_and_check_the_pin(self):
        self.pin("google-vertex")
        self.enterContext(mock.patch.object(Config, "EMBEDDING_ROUTE", "cloud-zdr"))
        seen = []
        await embeddings._post(["w"], [], "m", served_by("Google Vertex", seen))
        self.assertEqual(seen[0]["provider"], {"zdr": True, "only": ["google-vertex"]})
        for provider in ("Together", None):
            with self.assertRaises(routes.RouteError):
                await embeddings._post(["w"], [], "m", served_by(provider, []))


class ConnectRetryTest(unittest.IsolatedAsyncioTestCase):
    """A connection that never opened is tried once more; a second failure fails."""

    def setUp(self):
        self.enterContext(mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": "k"}))
        self.enterContext(mock.patch.object(routes, "CONNECT_RETRY_SECONDS", 0))

    def flaky(self, failures):
        seen, ok = [], served_by("Anyone", [])

        def handle(request):
            seen.append(1)
            if len(seen) <= failures:
                raise httpx2.ConnectTimeout("no route", request=request)
            return ok.handler(request)

        return httpx2.MockTransport(handle), seen

    async def test_one_dropped_connection_is_retried(self):
        transport, seen = self.flaky(1)
        served = await routes.chat(Route.CLOUD_ZDR, {"model": "m"}, transport)
        self.assertEqual((served.provider, len(seen)), ("Anyone", 2))

    async def test_two_dropped_connections_fail(self):
        transport, seen = self.flaky(2)
        with self.assertRaises(routes.RouteError):
            await routes.chat(Route.CLOUD_ZDR, {"model": "m"}, transport)
        self.assertEqual(len(seen), 2)
