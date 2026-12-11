import csv
import textwrap

import pandas as pd

data = pd.read_csv("data/clean_data/candidates_proposal.csv")

# New dataset exploration
data.columns

data["candidate"].unique()
data["district"].unique()

data["n_paragraphs"].describe()
data["n_chars"].describe()

# Making graphs for descriptive statistics

data.columns

data["party"].unique()

PARTY_EN = {
    # Major parties (several spellings from the bulletins)
    "自民党": "LDP",
    "自由民主党": "LDP",
    "中道改革連合": "Chudo",
    "中道": "Chudo",
    "国民民主党": "Kokumin",
    "日本維新の会": "Ishin",
    "参政党": "Sanseito",
    "日本共産党": "Communist",
    "れいわ新選組": "Reiwa",
    "公明党": "Komeito",
    "社民党": "Shaminto",
    "日本保守党": "Hoshuto",
    "チームみらい": "Team Mirai",
    "減税日本": "Genzei",
    "減税日本・ゆうこく連合": "Genzei",
    # Independents
    "無所属": "Independent",
    "無所属連合": "Independent",
    "自民党支持": "Independent",  # independent backed by the LDP (斉木武志)
    # Minor parties with 1-2 candidates each
    "消費税再生党": "Other",
    "日本自由党": "Other",
    "再生の道": "Other",
    "ジャパンファースト": "Other",
    "日本大和党": "Other",
    "世界平和党": "Other",
    "一番星": "Other",
    "核融合党": "Other",
    "未来進歩党": "Other",
}

data["party_en"] = data["party"].map(PARTY_EN)

# Any label not in the dict becomes NaN; this should only list nan
print("unmapped:", data.loc[data["party_en"].isna(), "party"].unique())

# No party printed on the bulletin (12 candidates)
# TODO: check these by hand against the official results, then add them above
data["party_en"] = data["party_en"].fillna("Unknown")

data["party_en"].value_counts()


data.to_csv("data/clean_data/clean_data.csv")
