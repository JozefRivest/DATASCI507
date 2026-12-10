"""Party labels in English, shared by the analysis scripts.

Usage:  from party_labels import add_party_en
        data = add_party_en(data)
"""

from pathlib import Path

import pandas as pd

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
    "公明党": "Komeito",  # one candidate, ran under the Komeito name on his own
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

# Candidates whose bulletin prints no party: filled in by hand, with a source
LOOKUP = Path("data/clean_data/party_lookup.csv")


def add_party_en(data):
    data = data.copy()
    data["party_on_bulletin"] = data["party"].notna()  # did they show a party?
    data["party_en"] = data["party"].map(PARTY_EN.get)

    if LOOKUP.exists():
        fixes = pd.read_csv(LOOKUP).dropna(subset=["confirmed_party_en"])
        fixes = dict(zip(fixes["file"], fixes["confirmed_party_en"]))
        hit = data["file"].isin(fixes)
        data.loc[hit, "party_en"] = data.loc[hit, "file"].map(fixes)

    unmapped = data.loc[data["party_en"].isna() & data["party"].notna(), "party"]
    if len(unmapped):
        print("WARNING unmapped party labels:", unmapped.unique())
    data["party_en"] = data["party_en"].fillna("Unknown")
    return data
