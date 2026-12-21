"""Approximate KST sunrise and sunset, using NOAA's General Solar Position Calculations."""

from calendar import isleap
from datetime import date, time
from functools import lru_cache
from math import acos, cos, degrees, pi, radians, sin, tan

DAEGU = (35.8714, 128.6014)


def coordinates(env):
    try:
        latitude = float(env["TELE_LATITUDE"])
        longitude = float(env["TELE_LONGITUDE"])
    except (KeyError, TypeError, ValueError):
        return DAEGU
    if 32 <= latitude <= 39 and 124 <= longitude <= 132:
        return latitude, longitude
    return DAEGU


@lru_cache(maxsize=4)
def daylight(day: date, location=DAEGU) -> tuple[time, time]:
    """Local times rounded to the minute, for South Korean coordinates."""
    latitude, longitude = location
    lat = radians(latitude)
    year_days = 366 if isleap(day.year) else 365
    angle = 2 * pi * (day.timetuple().tm_yday - 1) / year_days
    correction = 229.18 * (
        0.000075 + 0.001868 * cos(angle) - 0.032077 * sin(angle)
        - 0.014615 * cos(2 * angle) - 0.040849 * sin(2 * angle)
    )
    declination = (
        0.006918 - 0.399912 * cos(angle) + 0.070257 * sin(angle)
        - 0.006758 * cos(2 * angle) + 0.000907 * sin(2 * angle)
        - 0.002697 * cos(3 * angle) + 0.00148 * sin(3 * angle)
    )
    # 지평선에서 보이는 태양의 크기와 대기 굴절을 함께 반영한다.
    hour_angle = acos(
        cos(radians(90.833)) / (cos(lat) * cos(declination)) - tan(lat) * tan(declination)
    )
    noon = 12 * 60 + 9 * 60 - 4 * longitude - correction
    half_day = 4 * degrees(hour_angle)
    return time(*divmod(round(noon - half_day), 60)), time(*divmod(round(noon + half_day), 60))
