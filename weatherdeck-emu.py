#!/usr/bin/env python3
"""Fetch weather data and dump the exact Pebble watch payload to a JSON file."""

import argparse
from datetime import datetime, timezone
import json
import math
import sys
import urllib.parse
import urllib.request
import subprocess
import os

# Pebble AppMessage Keys mapping from module 5
MESSAGE_KEYS = {
    "AccentColor": 10020,
    "BackgroundColor": 10017,
    "CurrentCode": 10004,
    "CurrentCondition": 10003,
    "CurrentHumidity": 10033,
    "CurrentTemp": 10002,
    "CurrentWindDirection": 10029,
    "CurrentWindSpeed": 10028,
    "DayCodes": 10014,
    "DayHighs": 10011,
    "DayLabels": 10010,
    "DayLows": 10012,
    "DayPops": 10013,
    "DayPrecipTenths": 10038,
    "FixedLatitude": 10024,
    "FixedLongitude": 10025,
    "HourCodes": 10031,
    "HourLabels": 10007,
    "HourPops": 10009,
    "HourPrecipTenths": 10037,
    "HourTemps": 10008,
    "JSReady": 10034,
    "LocationMode": 10023,
    "LocationName": 10036,
    "OwmApiKey": 10026,
    "PrimaryColor": 10018,
    "QuietTime": 10035,
    "RefreshMinutes": 10021,
    "RequestWeather": 10000,
    "SecondaryColor": 10019,
    "TimeFormat": 10032,
    "TodayHigh": 10005,
    "TodayLow": 10006,
    "Units": 10022,
    "Use24Hour": 10001,
    "VibrateOnDisconnect": 10027,
    "WeatherProvider": 10016,
    "WeatherTimestamp": 10015,
    "WindUnit": 10030,
}

FORECAST_COUNT = 5
HOUR_SECONDS = 3600
OPEN_METEO_PRECIPITATION_START_SECONDS = 4 * HOUR_SECONDS
OPEN_METEO_DEFAULT_START_SECONDS = 7 * HOUR_SECONDS
CONDITION_SEVERITY = [0, 1, 2, 4, 5, 6, 3, 7]


def js_round(val: float) -> int:
    """Emulate Math.round() behavior for positive and negative numbers."""
    return math.floor(val + 0.5)


def map_open_meteo_code(code: int) -> int:
    if code == 0:
        return 0
    if code in (1, 2, 3):
        return 1
    if code in (45, 48):
        return 6
    if (51 <= code <= 67) or (80 <= code <= 82):
        return 3
    if (71 <= code <= 77) or code in (85, 86):
        return 4
    if code >= 95:
        return 5
    return 7


def map_open_weather_code(code: int) -> int:
    if 200 <= code < 300:
        return 5
    if 300 <= code < 600:
        return 3
    if 600 <= code < 700:
        return 4
    if 700 <= code < 800:
        return 6
    if code == 800:
        return 0
    if 801 <= code <= 804:
        return 1
    return 7


def condition_name(code: int) -> str:
    names = [
        "CLEAR",
        "PARTLY CLOUDY",
        "CLOUDY",
        "RAIN",
        "SNOW",
        "STORMS",
        "FOG",
        "UNKNOWN",
    ]
    return names[code] if 0 <= code < len(names) else "WEATHER"


def convert_open_weather_wind(
    speed: float, unit: str, wind_unit: str
) -> float:
    if unit == "imperial":
        return speed if wind_unit == "imperial" else speed * 1.609344
    return speed * 2.236936 if wind_unit == "imperial" else speed * 3.6


def request_json(url: str, timeout: int = 15) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "WeatherDeck-Python/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def fetch_open_meteo(
    lat: float, lon: float, unit: str, wind_unit: str
) -> dict:
    temp_unit = "fahrenheit" if unit == "imperial" else "celsius"
    speed_unit = "mph" if wind_unit == "imperial" else "kmh"
    params = {
        "latitude": str(lat),
        "longitude": str(lon),
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m,wind_direction_10m",
        "hourly": "temperature_2m,apparent_temperature,relative_humidity_2m,precipitation_probability,precipitation,weather_code,wind_speed_10m,wind_direction_10m,wind_gusts_10m",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code",
        "temperature_unit": temp_unit,
        "wind_speed_unit": speed_unit,
        "timezone": "auto",
        "timeformat": "unixtime",
        "past_days": "1",
        "forecast_days": "7",
    }
    url = f"https://api.open-meteo.com/v1/forecast?{urllib.parse.urlencode(params)}"
    data = request_json(url)

    hourly = []
    for i in range(len(data["hourly"]["time"])):
        prob = data["hourly"]["precipitation_probability"][i]
        hourly.append(
            {
                "timestamp": int(data["hourly"]["time"][i]),
                "temperature": js_round(data["hourly"]["temperature_2m"][i]),
                "realFeel": js_round(data["hourly"]["apparent_temperature"][i]),
                "humidity": max(
                    0,
                    min(
                        100,
                        js_round(data["hourly"]["relative_humidity_2m"][i]),
                    ),
                ),
                "precipitation": js_round(prob) if prob is not None else 0,
                "precipitationAmount": float(
                    data["hourly"]["precipitation"][i]
                ),
                "code": map_open_meteo_code(
                    int(data["hourly"]["weather_code"][i])
                ),
                "windSpeed": js_round(data["hourly"]["wind_speed_10m"][i]),
                "windDirection": (
                    (js_round(data["hourly"]["wind_direction_10m"][i]) % 360)
                    + 360
                )
                % 360,
                "windGust": js_round(data["hourly"]["wind_gusts_10m"][i]),
                "source": "open-meteo",
            }
        )

    daily = []
    for i in range(len(data["daily"]["time"])):
        pop = data["daily"]["precipitation_probability_max"][i]
        daily.append(
            {
                "timestamp": int(data["daily"]["time"][i]),
                "high": js_round(data["daily"]["temperature_2m_max"][i]),
                "low": js_round(data["daily"]["temperature_2m_min"][i]),
                "precipitation": js_round(pop) if pop is not None else 0,
                "code": map_open_meteo_code(
                    int(data["daily"]["weather_code"][i])
                ),
            }
        )

    tz = data.get("timezone", "")
    locality = tz.split("/")[-1].replace("_", " ").upper() if tz else "--"

    return {
        "current": {
            "temperature": js_round(data["current"]["temperature_2m"]),
            "realFeel": js_round(data["current"]["apparent_temperature"]),
            "code": map_open_meteo_code(
                int(data["current"]["weather_code"])
            ),
            "humidity": max(
                0,
                min(
                    100,
                    js_round(data["current"]["relative_humidity_2m"]),
                ),
            ),
            "windSpeed": js_round(data["current"]["wind_speed_10m"]),
            "windDirection": (
                (js_round(data["current"]["wind_direction_10m"]) % 360) + 360
            )
            % 360,
            "windUnit": wind_unit,
        },
        "hourly": hourly,
        "daily": daily,
        "utcOffset": int(data.get("utc_offset_seconds", 0)),
        "locationName": locality,
    }


def fetch_open_weather(
    lat: float, lon: float, unit: str, wind_unit: str, api_key: str
) -> dict:
    params = {
        "lat": str(lat),
        "lon": str(lon),
        "units": "imperial" if unit == "imperial" else "metric",
        "exclude": "minutely,alerts",
        "appid": api_key,
    }
    url = f"https://api.openweathermap.org/data/3.0/onecall?{urllib.parse.urlencode(params)}"
    data = request_json(url)

    hourly = []
    for pt in data.get("hourly", []):
        rain = (
            float(pt["rain"]["1h"])
            if pt.get("rain") and pt["rain"].get("1h") is not None
            else 0.0
        )
        snow = (
            float(pt["snow"]["1h"])
            if pt.get("snow") and pt["snow"].get("1h") is not None
            else 0.0
        )
        amount = max(0.0, rain) + max(0.0, snow)

        wind_gust = pt.get("wind_gust")
        hourly.append(
            {
                "timestamp": int(pt["dt"]),
                "temperature": js_round(pt["temp"]),
                "humidity": max(0, min(100, js_round(pt["humidity"]))),
                "precipitation": js_round((pt.get("pop", 0) or 0) * 100),
                "precipitationAmount": amount,
                "code": map_open_weather_code(int(pt["weather"][0]["id"])),
                "windSpeed": js_round(
                    convert_open_weather_wind(
                        pt["wind_speed"], unit, wind_unit
                    )
                ),
                "windDirection": ((js_round(pt["wind_deg"]) % 360) + 360) % 360,
                "windGust": (
                    js_round(
                        convert_open_weather_wind(wind_gust, unit, wind_unit)
                    )
                    if wind_gust is not None
                    else None
                ),
                "source": "open-weather",
            }
        )

    daily = []
    for pt in data.get("daily", []):
        daily.append(
            {
                "timestamp": int(pt["dt"]),
                "high": js_round(pt["temp"]["max"]),
                "low": js_round(pt["temp"]["min"]),
                "precipitation": js_round((pt.get("pop", 0) or 0) * 100),
                "code": map_open_weather_code(int(pt["weather"][0]["id"])),
            }
        )

    curr = data["current"]
    return {
        "current": {
            "temperature": js_round(curr["temp"]),
            "code": map_open_weather_code(int(curr["weather"][0]["id"])),
            "humidity": max(0, min(100, js_round(curr["humidity"]))),
            "windSpeed": js_round(
                convert_open_weather_wind(curr["wind_speed"], unit, wind_unit)
            ),
            "windDirection": ((js_round(curr["wind_deg"]) % 360) + 360) % 360,
            "windUnit": wind_unit,
        },
        "hourly": hourly,
        "daily": daily,
        "utcOffset": int(data.get("timezone_offset", 0)),
    }


def fetch_open_weather_location(
    lat: float, lon: float, api_key: str
) -> str | None:
    params = {
        "lat": str(lat),
        "lon": str(lon),
        "limit": "1",
        "appid": api_key,
    }
    url = f"https://api.openweathermap.org/geo/1.0/reverse?{urllib.parse.urlencode(params)}"
    try:
        data = request_json(url)
        if isinstance(data, list) and len(data) > 0 and data[0]:
            name = ""
            if data[0].get("local_names") and isinstance(
                data[0]["local_names"].get("en"), str
            ):
                name = data[0]["local_names"]["en"].strip()
            if not name and isinstance(data[0].get("name"), str):
                name = data[0]["name"].strip()
            if name:
                return " ".join(name.split()).upper()
    except Exception as e:
        print(f"OpenWeather geocode failed: {e}", file=sys.stderr)
    return None


def format_hour(timestamp: int, utc_offset: int, use_24_hour: bool) -> str:
    hour = datetime.fromtimestamp(
        timestamp + utc_offset, tz=timezone.utc
    ).hour
    if use_24_hour:
        return f"{hour:02d}"
    if hour == 0:
        return "12A"
    if hour == 12:
        return "12P"
    return f"{hour - 12}P" if hour > 12 else f"{hour}A"


def merge_hourly(open_meteo: dict, open_weather: dict | None, now: int) -> list:
    by_timestamp = {str(pt["timestamp"]): dict(pt) for pt in open_meteo["hourly"]}
    precip_cutoff = now + OPEN_METEO_PRECIPITATION_START_SECONDS
    default_cutoff = now + OPEN_METEO_DEFAULT_START_SECONDS

    if open_weather:
        for ow_pt in open_weather["hourly"]:
            key = str(ow_pt["timestamp"])
            if key not in by_timestamp:
                continue
            merged = by_timestamp[key]
            if ow_pt["timestamp"] < precip_cutoff:
                merged["precipitation"] = ow_pt["precipitation"]
                merged["precipitationAmount"] = ow_pt["precipitationAmount"]
            if ow_pt["timestamp"] < default_cutoff:
                for fld in (
                    "temperature",
                    "humidity",
                    "windSpeed",
                    "windDirection",
                    "windGust",
                    "code",
                ):
                    if ow_pt.get(fld) is not None:
                        merged[fld] = ow_pt[fld]
            if ow_pt["timestamp"] < precip_cutoff:
                merged["source"] = "open-weather"
            elif ow_pt["timestamp"] < default_cutoff:
                merged["source"] = "mixed"

    result = list(by_timestamp.values())
    result.sort(key=lambda x: x["timestamp"])
    return result


def most_used_condition(points: list, fallback_code: int = 0) -> int:
    counts: dict[int, int] = {}
    for pt in points:
        counts[pt["code"]] = counts.get(pt["code"], 0) + 1

    selected_code = fallback_code
    selected_count = 0
    selected_sev = CONDITION_SEVERITY[fallback_code]
    selected_ts = float("inf")

    for pt in points:
        code = pt["code"]
        cnt = counts[code]
        sev = (
            CONDITION_SEVERITY[code]
            if code < len(CONDITION_SEVERITY)
            else 0
        )
        if (
            cnt > selected_count
            or (cnt == selected_count and sev > selected_sev)
            or (
                cnt == selected_count
                and sev == selected_sev
                and pt["timestamp"] < selected_ts
            )
        ):
            selected_code = code
            selected_count = cnt
            selected_sev = sev
            selected_ts = pt["timestamp"]

    return selected_code


def summarize_calendar_day(
    hourly: list,
    target_dt: datetime,
    utc_offset: int,
    low_start_override: float | None = None,
) -> dict:
    day_start = target_dt.replace(tzinfo=timezone.utc).timestamp()
    day_end = day_start + 86400
    low_start = (
        low_start_override
        if low_start_override is not None
        else day_start + 43200
    )
    low_end = low_start + 86400

    day_points = []
    low_points = []
    high = -999
    low = 999
    precip = 0
    precip_amt = 0.0

    for pt in hourly:
        local_ts = pt["timestamp"] + utc_offset
        amt_local_ts = local_ts - 1

        if day_start <= local_ts < day_end:
            day_points.append(pt)
            high = max(high, pt["temperature"])
            precip = max(precip, pt["precipitation"])
        if (
            pt.get("precipitationAmount") is not None
            and pt["precipitationAmount"] >= 0
            and day_start <= amt_local_ts < day_end
        ):
            precip_amt += pt["precipitationAmount"]
        if low_start <= local_ts < low_end:
            low_points.append(pt)
            low = min(low, pt["temperature"])

    return {
        "high": high if day_points else -999,
        "low": low if low_points else -999,
        "precipitation": precip if day_points else 0,
        "precipitationAmount": precip_amt if day_points else 0.0,
        "code": most_used_condition(day_points, 0) if day_points else 7,
    }


def summarize_remaining_day(hourly: list, now: int, utc_offset: int) -> dict:
    dt = datetime.fromtimestamp(now + utc_offset, tz=timezone.utc)
    day_start = datetime(
        dt.year, dt.month, dt.day, tzinfo=timezone.utc
    ).timestamp()
    day_end = day_start + 86400

    local_now = now + utc_offset
    remaining_start = math.floor(local_now / HOUR_SECONDS) * HOUR_SECONDS
    low_start = max(remaining_start, day_start + 12 * HOUR_SECONDS)
    low_end = day_start + 36 * HOUR_SECONDS

    day_points = []
    low_points = []
    high = -999
    low = 999
    precip = 0
    precip_amt = 0.0

    for pt in hourly:
        local_ts = pt["timestamp"] + utc_offset
        amt_local_ts = local_ts - 1

        if remaining_start <= local_ts < day_end:
            day_points.append(pt)
            high = max(high, pt["temperature"])
            precip = max(precip, pt["precipitation"])
        if (
            pt.get("precipitationAmount") is not None
            and pt["precipitationAmount"] >= 0
            and remaining_start <= amt_local_ts < day_end
        ):
            precip_amt += pt["precipitationAmount"]
        if low_start <= local_ts < low_end:
            low_points.append(pt)
            low = min(low, pt["temperature"])

    return {
        "high": high if day_points else -999,
        "low": low if low_points else -999,
        "precipitation": precip if day_points else 0,
        "precipitationAmount": precip_amt if day_points else 0.0,
        "code": most_used_condition(day_points, 0) if day_points else 7,
    }


def summarize_today(hourly: list, now: int, utc_offset: int) -> dict:
    dt = datetime.fromtimestamp(now + utc_offset, tz=timezone.utc)
    target_date = datetime(dt.year, dt.month, dt.day)
    day_start = datetime(
        dt.year, dt.month, dt.day, tzinfo=timezone.utc
    ).timestamp()
    local_now = now + utc_offset

    low_start = (
        day_start - 43200 if local_now < day_start + 43200 else day_start + 43200
    )
    return summarize_calendar_day(hourly, target_date, utc_offset, low_start)


def summarize_days(hourly: list, now: int, utc_offset: int) -> list:
    dt = datetime.fromtimestamp(now + utc_offset, tz=timezone.utc)
    base_ts = datetime(
        dt.year, dt.month, dt.day, tzinfo=timezone.utc
    ).timestamp()
    day_names = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]

    summaries = []
    for i in range(FORECAST_COUNT):
        target_ts = base_ts + i * 86400
        target_dt = datetime.fromtimestamp(target_ts, tz=timezone.utc)
        if i == 0:
            summary = summarize_remaining_day(hourly, now, utc_offset)
        else:
            summary = summarize_calendar_day(
                hourly,
                datetime(target_dt.year, target_dt.month, target_dt.day),
                utc_offset,
            )
        summary["label"] = day_names[target_dt.weekday()]
        summaries.append(summary)
    return summaries


def build_payload(
    open_meteo: dict,
    open_weather: dict | None,
    use_24_hour: bool,
) -> dict:
    now = int(datetime.now(timezone.utc).timestamp())
    selected_current = (
        open_weather["current"] if open_weather else open_meteo["current"]
    )
    utc_offset = open_meteo["utcOffset"]

    hourly = merge_hourly(open_meteo, open_weather, now)
    next_hour = (now // 3600) * 3600 + 3600
    next_hours = [pt for pt in hourly if pt["timestamp"] >= next_hour][
        :FORECAST_COUNT
    ]

    today = summarize_today(hourly, now, utc_offset)
    days = summarize_days(hourly, now, utc_offset)

    return {
        "CurrentTemp": selected_current["temperature"],
        "CurrentCondition": condition_name(selected_current["code"]),
        "CurrentCode": selected_current["code"],
        "CurrentHumidity": selected_current["humidity"],
        "CurrentWindSpeed": selected_current["windSpeed"],
        "CurrentWindDirection": selected_current["windDirection"],
        "WindUnit": 1 if selected_current["windUnit"] == "imperial" else 0,
        "TodayHigh": today["high"],
        "TodayLow": today["low"],
        "HourLabels": "|".join(
            format_hour(pt["timestamp"], utc_offset, use_24_hour)
            for pt in next_hours
        ),
        "HourTemps": "|".join(str(pt["temperature"]) for pt in next_hours),
        "HourPops": "|".join(str(pt["precipitation"]) for pt in next_hours),
        "HourPrecipTenths": "|".join(
            str(
                max(
                    0,
                    min(
                        32767,
                        js_round(pt["precipitationAmount"] * 10),
                    ),
                )
            )
            for pt in next_hours
        ),
        "HourCodes": "|".join(str(pt["code"]) for pt in next_hours),
        "DayLabels": "|".join(d["label"] for d in days),
        "DayHighs": "|".join(str(d["high"]) for d in days),
        "DayLows": "|".join(str(d["low"]) for d in days),
        "DayPops": "|".join(str(d["precipitation"]) for d in days),
        "DayPrecipTenths": "|".join(
            str(
                max(
                    0,
                    min(
                        32767,
                        js_round(d["precipitationAmount"] * 10),
                    ),
                )
            )
            for d in days
        ),
        "DayCodes": "|".join(str(d["code"]) for d in days),
        "WeatherTimestamp": now,
        "WeatherProvider": 1 if open_weather else 0,
        "LocationName": f"RF: {selected_current['realFeel']}°",
        "TimeFormat": 0, # Always use 12h
        "BackgroundColor": "000000",
        "PrimaryColor": "FFFFFF",
        "SecondaryColor": "FFFFFF",
        "AccentColor": "FFFFFF",
    }


def main():
    parser = argparse.ArgumentParser(
        description="Fetch weather payload and write to JSON."
    )
    parser.add_argument(
        "--lat",
        type=float,
        default=40.47780092463651,
        help="Latitude (default: 39.7392)",
    )
    parser.add_argument(
        "--lon",
        type=float,
        default= -79.95856286968738,
        help="Longitude (default: -104.9903)",
    )
    parser.add_argument(
        "--units",
        choices=["imperial", "metric"],
        default="imperial",
        help="Temperature units",
    )
    parser.add_argument(
        "--wind-units",
        choices=["imperial", "metric"],
        default="imperial",
        help="Wind speed units",
    )
    parser.add_argument(
        "--12h",
        action="store_false",
        help="Use 12-hour format for hours",
    )
    parser.add_argument(
        "--owm-key",
        default="",
        help="Optional OpenWeatherMap One Call 3.0 API key",
    )
    parser.add_argument(
        "-o",
        "--output",
        default="payload.sh",
        help="Output JSON file path (default: payload.json)",
    )
    parser.set_defaults(use_24h=False)

    args = parser.parse_args()

    print(f"Fetching Open-Meteo for ({args.lat}, {args.lon})...")
    open_meteo_data = fetch_open_meteo(
        args.lat, args.lon, args.units, args.wind_units
    )

    open_weather_data = None
    if args.owm_key.strip():
        print("Fetching OpenWeather One Call data...")
        try:
            open_weather_data = fetch_open_weather(
                args.lat, args.lon, args.units, args.wind_units, args.owm_key
            )
        except Exception as err:
            print(f"OpenWeather One Call failed: {err}", file=sys.stderr)

        print("Fetching OpenWeather reverse geocode locality...")

    payload_named = build_payload(
        open_meteo_data, open_weather_data, args.use_24h
    )

    # Watch AppMessage uses numeric integer IDs as dictionary keys:
    payload_numeric = {
        MESSAGE_KEYS[k]: v
        for k, v in payload_named.items()
        if k in MESSAGE_KEYS
    }

    # output_content = {
    #     "named": payload_named,
    #     "numeric": payload_numeric,
    # }

    # with open(args.output, "w", encoding="utf-8") as f:
    #     json.dump(output_content, f, indent=2)

    # print(f"Payload dumped successfully to {args.output}")

    payload_cmds = [
        "#!/bin/bash",
        "source /home/mihir/pebbleos/.venv/bin/activate"
    ]

    for k,v in payload_numeric.items():
        payload_cmd = "pebble send-app-message --qemu --app-uuid c9a3b63d-6fe7-4de7-9d67-a7d815e8f147 "
        if type(v) == str:
            payload_cmd += "--string "
        if type(v) == int:
            payload_cmd += "--int "
        payload_cmd += f"{k}='{v}'"
        payload_cmds.append(payload_cmd)


    with open(args.output, "w", encoding="utf-8") as f:
        for cmd in payload_cmds:
            f.write(f"{cmd}\n")

    file_path = f"/home/mihir/pebbleos/{args.output}"
    os.chmod(file_path, 0o777)
    subprocess.run(file_path)

if __name__ == "__main__":
    main()