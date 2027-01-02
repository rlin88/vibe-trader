from datetime import date, timedelta

import holidays

NYSE: holidays.HolidayBase = holidays.financial_holidays("XNYS")


def prior_session(day: date) -> date:
    day -= timedelta(days=1)
    while day.weekday() >= 5 or day in NYSE:
        day -= timedelta(days=1)
    return day
