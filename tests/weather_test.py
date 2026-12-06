from tools.weather import get_weather
import json

result = get_weather("Томск")

print(json.dumps(
    result,
    ensure_ascii=False,
    indent=2
))