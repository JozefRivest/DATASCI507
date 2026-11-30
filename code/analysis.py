import json

import pandas as pd

catalinac18 = pd.read_csv(
    "data/catalinac_2018/all.1986-2009.reduced.csv", encoding="cp932"
)

catalinac18.head()
