
import os
import json

from tavily import TavilyClient


def search_web(query: str, max_results: int = 5) -> str:
    """
    Выполняет поиск информации в интернете.

    Args:
        query: Поисковый запрос.
        max_results: Максимальное количество результатов.

    Returns:
        JSON со списком найденных страниц.
    """

    api_key = os.getenv("TAVILY_API_KEY")

    if not api_key:
        return json.dumps({
            "success": False,
            "error": "TAVILY_API_KEY не найден"
        }, ensure_ascii=False)

    if not query.strip():
        return json.dumps({
            "success": False,
            "error": "Поисковый запрос пуст"
        }, ensure_ascii=False)

    max_results = max(1, min(max_results, 10))

    try:
        client = TavilyClient(api_key=api_key)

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

        return json.dumps({
            "success": True,
            "query": query,
            "results_count": len(results),
            "results": results
        }, ensure_ascii=False)

    except Exception as error:
        return json.dumps({
            "success": False,
            "error": str(error)
        }, ensure_ascii=False)
