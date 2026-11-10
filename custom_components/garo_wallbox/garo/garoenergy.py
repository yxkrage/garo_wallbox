from dataclasses import dataclass
from datetime import date, datetime
from math import isfinite


@dataclass(frozen=True)
class GaroEnergy:
    month: date
    daily: dict[date, float]
    meter_serial: str

    @classmethod
    def from_json(cls, data: dict, now: datetime) -> "GaroEnergy":
        if not isinstance(data, dict):
            raise ValueError("Invalid energy history response")
        timestamps = data.get("timestamps")
        values = data.get("values")
        if not isinstance(timestamps, list) or not isinstance(values, list) or len(timestamps) != len(values):
            raise ValueError("Energy history timestamps and values must have equal lengths")
        daily = {}
        for timestamp, value in zip(timestamps, values, strict=True):
            if isinstance(timestamp, bool) or not isinstance(timestamp, (int, float)):
                raise ValueError("Invalid energy history timestamp")
            day = datetime.fromtimestamp(timestamp / 1000, now.tzinfo).date()
            if (day.year, day.month) != (now.year, now.month) or day > now.date() or day in daily:
                raise ValueError("Energy history contains an unexpected day")
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value < 0:
                raise ValueError("Invalid daily charging energy")
            daily[day] = float(value)
        return cls(now.date().replace(day=1), daily, str(data.get("meterSerial", "")))

    @property
    def month_total(self) -> float:
        return round(sum(self.daily.values()), 6)
