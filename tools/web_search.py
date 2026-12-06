
import os
import json
import logging
import time

from tavily import TavilyClient

logger = logging.getLogger("burmalda.web_search")


def search_web(query: str, max_results: int = 5) -> str:
    """
    Выполняет поиск информации в интернете через Tavily.
    Возвращает JSON со списком найденных страниц.
    """

    start_time = time.perf_counter()

    logger.info("Начинаем веб-поиск: %s", query)

    api_key = os.getenv("TAVILY_API_KEY")

    if not api_key:
        logger.error("TAVILY_API_KEY не найден")
        return json.dumps({
            "success": False,
            "error": "TAVILY_API_KEY не найден. Проверь файл .env"
        }, ensure_ascii=False)

    if not isinstance(query, str) or not query.strip():
        return json.dumps({
            "success": False,
            "error": "Поисковый запрос пуст или некорректен"
        }, ensure_ascii=False)

    try:
        max_results = max(1, min(int(max_results), 10))

        client = TavilyClient(api_key=api_key)

        logger.info("Отправляем запрос в Tavily")

        response = client.search(
            query=query,
            max_results=max_results,
            search_depth="basic"
        )

        results = []

        for item in response.get("results", []):
            results.append({
                "title": item.get("title"),
                "url": item.get("url"),
                "content": item.get("content"),
                "score": item.get("score")
            })

        elapsed = time.perf_counter() - start_time

        logger.info(
            "Поиск завершён | результатов=%d | время=%.2f сек.",
            len(results),
            elapsed
        )

        return json.dumps({
            "success": True,
            "query": query,
            "results_count": len(results),
            "results": results
        }, ensure_ascii=False)

    except Exception as e:
        elapsed = time.perf_counter() - start_time

        logger.exception(
            "Ошибка веб-поиска | время=%.2f сек.",
            elapsed
        )

        return json.dumps({
            "success": False,
            "error": f"{type(e).__name__}: {e}"
        }, ensure_ascii=False)