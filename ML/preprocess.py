import pandas as pd

DST_MARCH = ["2011-03-27", "2012-03-25", "2013-03-31", "2014-03-30"]
DST_OCTOBER = ["2011-10-30", "2012-10-28", "2013-10-27", "2014-10-26"]

def fix_dst(series):
    s = series.copy()
    for d in DST_OCTOBER:
        s[f"{d} 01:00":f"{d} 01:45"] /= 2
    for d in DST_MARCH:
        s[f"{d} 01:00":f"{d} 01:45"] = None
    return s.interpolate()

def load_meter(meter, path="LD2011_2014.txt"):
    df = pd.read_csv(path, sep=";", decimal=",", index_col=0, parse_dates=True,
                     usecols=lambda c: c == meter or c.startswith("Unnamed"))
    return fix_dst(df[meter])

if __name__ == "__main__":
    s = load_meter("MT_156")
    print(s.shape, s.min().round(2), s.max().round(2))
