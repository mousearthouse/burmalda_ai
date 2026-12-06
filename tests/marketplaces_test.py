import io
import json
import os
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from tools.marketplaces import ALI_ORIGIN, CBR_URL, SIMA_ORIGIN, search_marketplaces


def ali_page(products: list[dict]) -> bytes:
    data = {"data": {"root": {"fields": {"mods": {"itemList": {"content": products}}}}}}
    return ("<html><script>window._dida_config_._init_data_={data: " + json.dumps(data) + "};</script></html>").encode()


class MarketplacesTest(unittest.TestCase):
    @patch("tools.marketplaces._fetch")
    def test_reads_real_catalog_formats_and_filters_total_ruble_cost(self, fetch):
        headphones = {
            "productId": "123",
            "title": {"displayTitle": "Наушники"},
            "prices": {"salePrice": {"currencyCode": "EUR", "minPrice": 5}},
        }
        def response(url, accept):
            if url.startswith(ALI_ORIGIN):
                return ali_page([headphones, headphones])
            if url.startswith(SIMA_ORIGIN):
                self.assertEqual(parse_qs(urlsplit(url).query)["q"], ["наушники"])
                return json.dumps({"items": [
                    {"itemUrl": "/43/lot/", "name": "Партия", "price": 300,
                     "currency": "RUB", "minimum_order_quantity": "2"},
                    {"itemUrl": "/44/single/", "name": "Штучный товар", "retail_price": 400,
                     "price": 350, "currency": "RUB"},
                ]}).encode()
            self.assertEqual(url, CBR_URL)
            return b'<ValCurs Date="05.12.2026"><Valute><CharCode>EUR</CharCode><Nominal>1</Nominal><Value>90,00</Value></Valute></ValCurs>'

        fetch.side_effect = response
        output = search_marketplaces("наушники", max_price_rub=500, marketplaces=["AliExpress", "Сима-ленд"])
        ali, sima = output["marketplaces"]
        self.assertEqual(output["exchange_rate_date"], "05.12.2026")
        self.assertEqual(len(ali["results"]), 1)
        self.assertEqual(ali["results"][0]["price"], 5)
        self.assertEqual(ali["results"][0]["total_rub"], 450)
        self.assertEqual(ali["results"][0]["url"], "https://www.aliexpress.com/item/123.html")
        self.assertEqual([offer["total_rub"] for offer in sima["results"]], [400])

    @patch("tools.marketplaces._fetch")
    def test_keeps_other_catalog_when_one_is_unavailable(self, fetch):
        def response(url, accept):
            if url.startswith(ALI_ORIGIN):
                raise RuntimeError("HTTP 403")
            return b'{"items":[{"itemUrl":"/44/single/","name":"Headphones","price":400,"currency":"RUB"}]}'

        fetch.side_effect = response
        ali, sima = search_marketplaces("наушники", marketplaces=["AliExpress", "Сима-ленд"])["marketplaces"]
        self.assertIn("error", ali)
        self.assertEqual(sima["results"][0]["total_rub"], 400)
        self.assertEqual(fetch.call_count, 2)

    @patch.dict(os.environ, {"BHAPI_WB_API_KEY": "test-wb", "BHAPI_OZON_API_KEY": "test-ozon"})
    @patch("tools.marketplaces.urlopen")
    def test_reads_wildberries_and_ozon_through_bhapi(self, open_url):
        def response(request, timeout):
            self.assertEqual(request.get_method(), "POST")
            self.assertEqual(json.loads(request.data)["query"], "наушники")
            if request.full_url == "https://bhapi.ru/wb/api/v1/search":
                self.assertEqual(request.unredirected_hdrs["X-api-token"], "test-wb")
                self.assertEqual(json.loads(request.data)["max_price"], 5000)
                data = {"products": [{
                    "description": "Наушники WB",
                    "link": "https://www.wildberries.ru/catalog/42/detail.aspx",
                    "price": 3199,
                }]}
            else:
                self.assertEqual(request.full_url, "https://bhapi.ru/ozon/api/v2/search")
                self.assertEqual(request.unredirected_hdrs["X-api-token"], "test-ozon")
                data = {"items": [
                    {"title": "Наушники Ozon", "url": "https://www.ozon.ru/product/42/?from=test",
                     "price": 4090, "currency": "RUB"},
                    {"title": "Дороже бюджета", "url": "https://www.ozon.ru/product/43/",
                     "price": 6000, "currency": "RUB"},
                ]}
            self.assertNotIn("X-api-token", request.headers)
            return io.BytesIO(json.dumps({"status": "ok", "data": data}).encode())

        open_url.side_effect = response
        result = search_marketplaces("наушники", 5000, marketplaces=["Wildberries", "Ozon"])
        self.assertEqual(open_url.call_count, 2)
        wb, ozon = result["marketplaces"]
        self.assertEqual([wb["source"], ozon["source"]], ["BHAPI", "BHAPI"])
        self.assertEqual(wb["results"][0]["total_rub"], 3199)
        self.assertEqual([item["total_rub"] for item in ozon["results"]], [4090])
        self.assertEqual(ozon["results"][0]["url"], "https://www.ozon.ru/product/42/")

    @patch.dict(os.environ, {"BHAPI_WB_API_KEY": "", "BHAPI_OZON_API_KEY": ""})
    @patch("tools.marketplaces.urlopen")
    def test_requests_configuration_before_using_an_unconfigured_marketplace(self, open_url):
        result = search_marketplaces("наушники", marketplaces=["Ozon", "Wildberries"])
        error_messages = [market["error"] for market in result["marketplaces"]]
        self.assertIn("BHAPI_OZON_API_KEY", error_messages[0])
        self.assertIn("BHAPI_WB_API_KEY", error_messages[1])
        open_url.assert_not_called()


if __name__ == "__main__":
    unittest.main()
