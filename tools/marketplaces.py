import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, InvalidOperation
from functools import partial
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree


SIMA_ORIGIN = "https://www.sima-land.ru"
ALI_ORIGIN = "https://www.aliexpress.com"
CBR_URL = "https://www.cbr.ru/scripts/XML_daily.asp"
BHAPI_ORIGIN = "https://bhapi.ru"
BHAPI_KEYS = {"Wildberries": "BHAPI_WB_API_KEY", "Ozon": "BHAPI_OZON_API_KEY"}
ALI_CATALOG = re.compile(r"_init_data_\s*=\s*\{\s*data\s*:\s*(?=\{)")
RESULTS_PER_MARKETPLACE = 3
MAX_RESPONSE_BYTES = 5 * 1024 * 1024


def _fetch(
    url: str, accept: str, *,
    payload: dict | None = None,
    token: str | None = None,
    timeout: int = 10,
) -> bytes:
    headers = {"Accept": accept, "Accept-Language": "ru", "User-Agent": "Burmalda/1.0"}
    body = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload).encode("utf-8")
    request = Request(url, headers=headers, data=body)
    if token:
        request.add_unredirected_header("X-API-Token", token)

    try:
        with urlopen(request, timeout=timeout) as response:
            data = response.read(MAX_RESPONSE_BYTES + 1)
    except HTTPError as error:
        error.close()
        raise RuntimeError(f"HTTP {error.code}") from error
    except (OSError, URLError) as error:
        raise RuntimeError("Источник недоступен") from error

    if len(data) > MAX_RESPONSE_BYTES:
        raise ValueError("Ответ каталога слишком большой")
    return data


def _price(value) -> Decimal | None:
    try:
        amount = Decimal(str(value).replace(",", "."))
    except InvalidOperation:
        return None
    return amount if amount.is_finite() and amount > 0 else None


def _search_sima(query: str) -> list[dict]:
    params = urlencode({
        "q": query,
        "per-page": 24,
        "fields": "sid,name,itemUrl,price,retail_price,currency,minimum_order_quantity",
    })
    payload = json.loads(_fetch(f"{SIMA_ORIGIN}/api/v3/item/?{params}", "application/json"))
    offers = []
    for item in payload["items"]:
        path = item.get("itemUrl") or ""
        price = _price(item.get("retail_price")) or _price(item.get("price"))
        if path.startswith("/") and not path.startswith("//") and item.get("name") and price:
            offers.append({
                "title": item["name"],
                "url": f"{SIMA_ORIGIN}{path}",
                "price": price,
                "currency": item.get("currency") or "RUB",
                "minimum_quantity": _price(item.get("minimum_order_quantity")) or Decimal(1),
            })
    return offers


def _search_aliexpress(query: str) -> list[dict]:
    slug = quote("-".join(query.split()), safe="")
    page = _fetch(f"{ALI_ORIGIN}/w/wholesale-{slug}.html", "text/html").decode("utf-8")
    catalog = ALI_CATALOG.search(page)
    if catalog is None:
        raise ValueError("AliExpress не вернул данные каталога")

    data, _ = json.JSONDecoder().raw_decode(page, catalog.end())
    items = data["data"]["root"]["fields"]["mods"]["itemList"]["content"]
    offers = []
    for item in items:
        product_id = str(item.get("productId") or "")
        title = (item.get("title") or {}).get("displayTitle")
        sale = (item.get("prices") or {}).get("salePrice") or {}
        price = _price(sale.get("minPrice"))
        currency = sale.get("currencyCode")
        if product_id.isascii() and product_id.isdecimal() and title and price and currency:
            offers.append({
                "title": title,
                "url": f"{ALI_ORIGIN}/item/{product_id}.html",
                "price": price,
                "currency": currency,
                "minimum_quantity": Decimal(1),
            })
    return offers


def _search_bhapi(marketplace: str, query: str, max_price_rub: int | None) -> list[dict]:
    env_key = BHAPI_KEYS[marketplace]
    token = os.getenv(env_key, "").strip()
    if not token:
        raise RuntimeError(f"Добавь {env_key} в .env для доступа через BHAPI")

    if marketplace == "Wildberries":
        endpoint = "/wb/api/v1/search"
        payload = {"query": query, "max_links": 24}
        if max_price_rub is not None:
            payload["max_price"] = max_price_rub
        items_key, title_key, url_key = "products", "description", "link"
        host = "wildberries.ru"
    else:
        endpoint = "/ozon/api/v2/search"
        payload = {"query": query, "result_limit": 24, "include_filters": False,
                   "options": {"timeout_seconds": 30}}
        items_key, title_key, url_key = "items", "title", "url"
        host = "ozon.ru"

    try:
        raw = _fetch(f"{BHAPI_ORIGIN}{endpoint}", "application/json", payload=payload, token=token, timeout=45)
    except RuntimeError as error:
        if str(error) in ("HTTP 401", "HTTP 403"):
            raise RuntimeError(f"BHAPI не принял {env_key} или доступ к {marketplace} истёк") from error
        if str(error) == "HTTP 429":
            raise RuntimeError(f"BHAPI ограничил запросы к {marketplace}") from error
        raise

    response = json.loads(raw)
    if response["status"] != "ok":
        raise RuntimeError(f"BHAPI не вернул выдачу для {marketplace}")

    offers = []
    for item in response["data"][items_key]:
        title = item.get(title_key)
        price = _price(item.get("price"))
        currency = "RUB" if marketplace == "Wildberries" else item.get("currency")
        url = urlsplit(item.get(url_key) or "")
        if not (
            title and price and currency and url.scheme == "https"
            and url.hostname in (host, f"www.{host}") and url.path
        ):
            continue
        offers.append({
            "title": title,
            "url": urlunsplit(("https", url.hostname, url.path, "", "")),
            "price": price,
            "currency": currency,
            "minimum_quantity": Decimal(1),
        })
    return offers


def _ruble_rates(currencies: set[str]) -> tuple[dict[str, Decimal], str | None]:
    rates = {"RUB": Decimal(1)}
    if not currencies - rates.keys():
        return rates, None

    xml = ElementTree.fromstring(_fetch(CBR_URL, "application/xml"))
    for entry in xml.findall("Valute"):
        code = entry.findtext("CharCode")
        if code in currencies:
            value = _price(entry.findtext("Value"))
            nominal = _price(entry.findtext("Nominal"))
            if value and nominal:
                rates[code] = value / nominal
    return rates, xml.get("Date")


def _search_marketplace(name: str, search, query: str) -> dict:
    market = {"marketplace": name, "source": "BHAPI" if name in BHAPI_KEYS else "каталог площадки"}
    try:
        return {**market, "results": search(query)}
    except RuntimeError as error:
        return {**market, "results": [], "error": str(error)}
    except (ValueError, KeyError, TypeError):
        return {**market, "results": [], "error": "Изменился формат выдачи каталога"}


def search_marketplaces(
    query: str,
    max_price_rub: int | None = None,
    marketplaces: list[str] | None = None,
) -> dict:
    query = " ".join(query.split())
    if not query:
        raise ValueError("Укажи название товара")
    if max_price_rub is not None and max_price_rub <= 0:
        raise ValueError("Бюджет должен быть больше нуля")

    sources = {"AliExpress": _search_aliexpress, "Сима-ленд": _search_sima}
    sources.update({
        name: partial(_search_bhapi, name, max_price_rub=max_price_rub)
        for name in BHAPI_KEYS
    })
    if marketplaces is None:
        selected = [
            name for name in sources
            if name not in BHAPI_KEYS or os.getenv(BHAPI_KEYS[name], "").strip()
        ]
    else:
        if not marketplaces or any(not isinstance(name, str) or name not in sources for name in marketplaces):
            raise ValueError("Выбери площадки из " + ", ".join(sources))
        selected = list(dict.fromkeys(marketplaces))

    with ThreadPoolExecutor(max_workers=len(selected)) as pool:
        futures = [pool.submit(_search_marketplace, name, sources[name], query) for name in selected]
        market_results = [future.result() for future in futures]

    currencies = {offer["currency"] for market in market_results for offer in market["results"]}
    rates_error = None
    try:
        rates, rates_date = _ruble_rates(currencies)
    except (RuntimeError, ValueError, ElementTree.ParseError):
        rates, rates_date = {"RUB": Decimal(1)}, None
        rates_error = "Курс ЦБ недоступен. Цены в других валютах показаны без пересчёта."

    for market in market_results:
        matches = []
        seen = set()
        for item in market["results"]:
            rate = rates.get(item["currency"])
            total_rub = item["price"] * item["minimum_quantity"] * rate if rate else None
            if max_price_rub is not None and (total_rub is None or total_rub > max_price_rub):
                continue
            if item["url"] in seen:
                continue
            seen.add(item["url"])
            matches.append({
                **item,
                "price": float(item["price"]),
                "minimum_quantity": float(item["minimum_quantity"]),
                "total_rub": float(round(total_rub, 2)) if total_rub is not None else None,
            })
            if len(matches) >= RESULTS_PER_MARKETPLACE:
                break
        market["results"] = matches

    return {
        "query": query,
        "max_price_rub": max_price_rub,
        "marketplaces": market_results,
        "exchange_rate_date": rates_date,
        "exchange_rate_error": rates_error,
        "price_note": (
            "Цены из поисковой выдачи. total_rub учитывает минимальное количество товара и курс ЦБ. "
            "Цена AliExpress указана от минимального варианта. Доставка и условия оформления зависят от региона."
        ),
    }
