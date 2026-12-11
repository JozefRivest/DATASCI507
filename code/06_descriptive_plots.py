import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

data = pd.read_csv("data/clean_data/clean_data.csv")

# Number of characters

order = data.groupby("party_en")["n_chars"].mean().sort_values().index

fig, avg_char = plt.subplots(figsize=(3.5, 3))
avg_char = sns.pointplot(
    data=data,
    estimator="mean",
    y="party_en",
    x="n_chars",
    color="black",
    order=order,
    errorbar="ci",
    join=False,
)
sns.set_theme(context="paper", style="white")
avg_char.set_ylabel(" ")
avg_char.set_xlabel("Average number of character per bulletin")
avg_char.tick_params(axis="both")
plt.savefig("paper/figures/avg_char.pdf", bbox_inches="tight")
plt.show()
plt.close("all")

# Number of paragraphs

filtered_data = data[data["party_en"] != "Other"]
order = filtered_data.groupby("party_en")["n_paragraphs"].mean().sort_values().index

fig, avg_par = plt.subplots(figsize=(3.5, 3))
avg_par = sns.pointplot(
    data=filtered_data,
    estimator="mean",
    y="party_en",
    x="n_paragraphs",
    order=order,
    color="black",
    errorbar="ci",
    join=False,
)
avg_par.set_ylabel(" ")
avg_par.set_xlabel("Average number of paragraphs per bulletins")
sns.set_theme(context="paper", style="white")
avg_par.tick_params(axis="both")
plt.savefig("paper/figures/avg_par.pdf", bbox_inches="tight")
plt.show()
plt.close("all")
