import pandas as pd
a = pd.read_csv("old_raw.csv")
b = pd.read_csv("raw.csv")
pd.concat([a, b], ignore_index=True).to_csv("raw_combined.csv", index=False)