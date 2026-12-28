"""Frozen settings and feature groups for the historical runs."""
from synthetic.src.panel import A as A_FEATURES, B as NET_FEATURES

LGB = dict(n_estimators=400, learning_rate=0.03, num_leaves=31, min_child_samples=100,
           subsample=0.8, subsample_freq=1, colsample_bytree=0.8, verbose=-1)
SEEDS = (0, 1, 2)

NEW = {
    "VII": ["repurchase_nav", "substitution_nav"],
    "X_5": ["liquidity_0_nav", "liquidity_30_nav", "liquidity_90_nav", "liquidity_gt360_nav"],
    "IX": ["buy_mean_bounded", "buy_nonzero", "sell_mean_bounded", "sell_nonzero"],
    "V_VI": ["early_retained_nav", "early_unretained_nav"],
}
EXTENDED = {
    "subordination": ["subordination_share"],
    "flows": ["subscriptions_nav", "redemptions_nav", "requests_nav"],
    "debtors": ["debtor_top1_share", "debtor_disclosed_share"],
    "sectors": ["sector_hhi"],
}
