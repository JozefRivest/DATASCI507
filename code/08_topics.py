import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

data = pd.read_csv("data/clean_data/clean_data.csv")

LOCAL = [
    "地元",  # local area / hometown base
    "地域",  # region, community
    "ふるさと",  # hometown
    "道路",  # roads
    "鉄道",  # railways
    "公共交通",  # public transport
    "観光",  # tourism
    "まちづくり",  # town development
    "地場産業",  # local industry
    "河川",  # rivers (flood works)
]

NATIONAL = [
    "外交",  # foreign policy
    "防衛",  # defence
    "憲法",  # constitution
    "安全保障",  # security
    "日米",  # Japan-US relations
    "社会保障",  # social security
    "年金",  # pensions
    "消費税",  # consumption tax
    "物価高",  # rising prices
    "外国人",  # foreign nationals / immigration
]

text = data["text"].str.replace(r"\s", "", regex=True)

data["n_local"] = text.str.count("|".join(LOCAL))
data["n_national"] = text.str.count("|".join(NATIONAL))

data.groupby("party_en")[["n_local", "n_national"]].sum()

data["national_share"] = data["n_national"] / (data["n_national"] + data["n_local"])

data["national_share"].isna().sum()

data.groupby("party_en")["national_share"].mean().sort_values()

drop = ["Komeito", "Unknown", "Other"]
plot_data = data[~data["party_en"].isin(drop)]

order = plot_data.groupby("party_en")["national_share"].mean().sort_values().index

fig, ax = plt.subplots(figsize=(3.5, 3))
ax = sns.pointplot(
    data=plot_data,
    x="national_share",
    y="party_en",
    color="black",
    order=order,
    errorbar="ci",
    linestyle="none",
)
ax.set_xlabel("National share of theme words")
ax.set_ylabel(" ")
ax.tick_params(axis="both")
plt.tight_layout()
plt.savefig("paper/figures/national_share.pdf")
plt.show()
plt.close("all")
