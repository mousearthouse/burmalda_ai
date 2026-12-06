
import json
import logging
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError


logger = logging.getLogger(__name__)

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"

WEATHER_CODES = {
    0: "Ясно",
    1: "Преимущественно ясно",
    2: "Переменная облачность",
    3: "Пасмурно",
    45: "Туман",
    48: "Изморозь",
    51: "Лёгкая морось",
    53: "Умеренная морось",
    55: "Сильная морось",
    56: "Лёгкая ледяная морось",
    57: "Сильная ледяная морось",
    61: "Небольшой дождь",
    63: "Умеренный дождь",
    65: "Сильный дождь",
    66: "Лёгкий ледяной дождь",
    67: "Сильный ледяной дождь",
    71: "Небольшой снег",
    73: "Умеренный снег",
    75: "Сильный снег",
    77: "Снежные зёрна",
    80: "Небольшой ливень",
    81: "Умеренный ливень",
    82: "Сильный ливень",
    85: "Небольшой снегопад",
    86: "Сильный снегопад",
    95: "Гроза",
    96: "Гроза с небольшим градом",
    99: "Гроза с сильным градом",
}


def _get_json(url: str, params: dict) -> dict:
    query = urlencode(params)
    request = Request(
        f"{url}?{query}",
        headers={"User-Agent": "BurmaldaAI/1.0"},
    )

    try:
        with urlopen(request, timeout=15) as response:
            return json.loads(response.read().decode("utf-8"))

    except HTTPError as error:
        logger.error("Weather API HTTP error: %s", error.code)
        raise RuntimeError(
            f"Сервис погоды вернул HTTP {error.code}"
        ) from error

    except URLError as error:
        logger.error("Weather API connection error: %s", error)
        raise RuntimeError(
            "Не удалось подключиться к сервису погоды. "
            "Проверь подключение к интернету."
        ) from error

    except TimeoutError as error:
        raise RuntimeError(
            "Сервис погоды не ответил вовремя."
        ) from error

    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise RuntimeError(
            "Сервис погоды вернул некорректный ответ."
        ) from error


def get_weather(city: str) -> dict:
    """
    Получить текущую погоду и прогноз на три дня.

    Args:
        city: Название города.

    Returns:
        Словарь с текущей погодой и прогнозом.
    """

    city = city.strip()

    if not city:
        return {"error": "Не указано название города."}

    try:
        # 1. Ищем координаты города
        location_data = _get_json(
            GEOCODING_URL,
            {
                "name": city,
                "count": 5,
                "language": "ru",
                "format": "json",
            },
        )

        locations = location_data.get("results", [])

        if not locations:
            return {
                "error": f"Не удалось найти город «{city}»."
            }

        location = locations[0]

        latitude = location["latitude"]
        longitude = location["longitude"]

        city_name = location["name"]
        country = location.get("country", "")
        timezone = location.get("timezone", "auto")

        # 2. Получаем погоду и прогноз
        weather_data = _get_json(
            WEATHER_URL,
            {
                "latitude": latitude,
                "longitude": longitude,
                "current": (
                    "temperature_2m,"
                    "relative_humidity_2m,"
                    "apparent_temperature,"
                    "is_day,"
                    "precipitation,"
                    "weather_code,"
                    "wind_speed_10m"
                ),
                "daily": (
                    "weather_code,"
                    "temperature_2m_max,"
                    "temperature_2m_min,"
                    "precipitation_probability_max"
                ),
                "forecast_days": 3,
                "timezone": timezone,
            },
        )

        current = weather_data.get("current", {})
        daily = weather_data.get("daily", {})

        if not current:
            return {
                "error": "Не удалось получить текущую погоду."
            }

        current_code = current.get("weather_code")

        forecast = []

        dates = daily.get("time", [])

        for index, forecast_date in enumerate(dates):
            code = daily["weather_code"][index]

            forecast.append({
                "date": forecast_date,
                "condition": WEATHER_CODES.get(
                    code, "Неизвестные условия"
                ),
                "temperature_max": daily[
                    "temperature_2m_max"
                ][index],
                "temperature_min": daily[
                    "temperature_2m_min"
                ][index],
                "precipitation_probability": daily[
                    "precipitation_probability_max"
                ][index],
            })

        return {
            "city": city_name,
            "country": country,
            "timezone": timezone,
            "current": {
                "temperature": current.get("temperature_2m"),
                "feels_like": current.get("apparent_temperature"),
                "humidity": current.get("relative_humidity_2m"),
                "wind_speed": current.get("wind_speed_10m"),
                "precipitation": current.get("precipitation"),
                "condition": WEATHER_CODES.get(
                    current_code, "Неизвестные условия"
                ),
                "is_day": bool(current.get("is_day")),
                "observed_at": current.get("time"),
            },
            "forecast": forecast,
            "temperature_unit": weather_data.get(
                "current_units", {}
            ).get("temperature_2m", "°C"),
            "wind_speed_unit": weather_data.get(
                "current_units", {}
            ).get("wind_speed_10m", "km/h"),
            "source": "Open-Meteo",
        }

    except (KeyError, IndexError, TypeError) as error:
        logger.exception("Invalid weather API response")
        return {
            "error": "Не удалось обработать данные о погоде.",
            "details": str(error),
        }

    except RuntimeError as error:
        return {"error": str(error)}
