"""Bilingual (English / Hong Kong Traditional Chinese) translation catalog."""

from __future__ import annotations

SUPPORTED_LANGS = ("en", "zh_HK")

UI_TEXT: dict[str, dict[str, str]] = {
    "en": {
        "page_title": "Hong Kong Cross-Border Flow & Retail Leakage Engine",
        "sidebar_title": "🇭🇰 HK Retail Leakage Engine",
        "sidebar_caption": "Cross-Border Flow, Causal Shock Attribution & Store Operations Planner",
        "lang_button": "切換至 繁體中文",
        "badge_live_title": "Data Mode: Official Live",
        "badge_live_sub": "DATA.GOV.HK / C&SD / HKO",
        "badge_demo_title": "Data Mode: Calibrated Demo Snapshot",
        "badge_demo_sub": "Schema-exact offline HK dataset. Run <code>make fetch-live</code> for official live feeds.",
        "analysis_window": "Analysis Window",
        "window_post": "Post-Reopening (Feb 2023–Latest)",
        "window_full": "Full Available History (Incl. Benchmarks)",
        "date_range": "Daily Border Date Range",
        "ncpi_weights_md": (
            "**NCPI Spend Weights (HKTB-calibrated)**\n"
            "- Overnight Visitor: `+1.00`\n"
            "- Same-Day Visitor: `+0.28`\n"
            "- Northbound HK Resident: `-0.35`\n"
            "- Air/Sea Long-Haul Resident: `-0.65`"
        ),
        "tab_1": "1. Executive Brief",
        "tab_2": "2. Border Flow & Checkpoint Radar",
        "tab_3": "3. Causal Shock Lab",
        "tab_4": "4. Store Staffing & Inventory Simulator",
        "kpi_wknd_nb": "Avg Fri–Sun Northbound Outbound (90d)",
        "kpi_wknd_delta": "vs prior 90d",
        "kpi_ncpi": "Daily Net Consumption Pressure (NCPI)",
        "kpi_ncpi_pos": "Net Inbound Surplus",
        "kpi_ncpi_neg": "Net Outbound Drag",
        "kpi_offset": "Tourism Offset Ratio (90d)",
        "kpi_offset_sub": "Spend-weighted Vis / Outbound",
        "kpi_retail_rec": "Total Retail vs. 2018–19",
        "chart_retail_title": "Structural Shift: Monthly Retail Sales vs. 2018–19 Pre-COVID Baseline",
        "chart_retail_actual": "Actual Retail Sales (HK$M)",
        "chart_retail_bench": "2018–19 Same-Month Pre-COVID Benchmark",
        "chart_retail_y": "HK$ Millions",
        "chart_quad_title": "Category Vulnerability Quadrant: Leakage vs. Tourism Lift",
        "chart_quad_x": "Northbound Leakage Elasticity (more negative = higher local bleed)",
        "chart_quad_y": "Weighted Inbound Visitor Elasticity (higher = tourist levered)",
        "archetype_legend": "Archetype",
        "exec_insight": (
            "**Key Executive Insight**: Local mass-market categories (**Supermarkets**, **Food, Alcohol & Tobacco**) "
            "exhibit steep negative northbound leakage elasticity with minimal inbound visitor offset, whereas "
            "**Jewellery, Watches & Luxury** and **Medicines & Cosmetics** remain strongly levered to overnight visitor inflows "
            "and Golden Week / Shenzhen IVS policy surges."
        ),
        "chart_ncpi_title": "Daily Spending-Weighted Net Consumption Pressure Index (NCPI) & Rolling Baselines",
        "chart_ncpi_raw": "Daily Raw NCPI",
        "chart_ncpi_7d": "7-Day Moving Avg",
        "chart_ncpi_30d": "30-Day Moving Avg",
        "chart_ncpi_y": "Spend-Weighted Net Consumer-Days",
        "ivs_annotation": "Dec 1, 2024 Shenzhen Multi-Entry IVS",
        "chart_cp_title": "Checkpoint Corridor Share Shift (Resident Departures)",
        "chart_cp_y": "Share of HK Resident Departures (%)",
        "chart_hm_title": "Day-of-Week Northbound Leakage Intensity Heatmap",
        "chart_hm_x": "Day of Week",
        "chart_hm_y": "Year",
        "chart_hm_color": "Avg Departures",
        "shock_header": "Flagship Hong Kong Causal Shock Case Studies (Daily Counterfactual & ITS)",
        "shock_select": "Select Causal Shock Study",
        "shock_actual": "Daily Avg Actual",
        "shock_cf": "Daily Counterfactual Baseline",
        "shock_eff": "Causal Daily Effect (90% CI)",
        "shock_cum": "Cumulative Window",
        "shock_ci": "Counterfactual 90% CI",
        "shock_win": "Shock Window",
        "forest_title": "Monthly Category Elasticity Forest Plot (HAC OLS 90% CI vs. RidgeCV)",
        "forest_nb": "Northbound Leakage Elasticity (HAC 90% CI)",
        "forest_vis": "Inbound Visitor Elasticity (HAC 90% CI)",
        "forest_x": "Log-Log Elasticity (% Retail Volume Change per +1% Flow Change)",
        "reg_expander": "View Full Category Regression Table (HAC OLS + RidgeCV)",
        "sim_title": "Store-Profile What-If Holiday & Weather Simulator",
        "sim_caption": "Translate macro border elasticity models into actionable store shift staffing and inventory replenishment orders.",
        "sim_cat": "Retail Category",
        "sim_period": "Upcoming Period / Calendar Event",
        "sim_weather": "Forecast Weather Scenario",
        "sim_policy": "Cross-Border Policy Regime",
        "sim_store_hdr": "Optional Store Baseline Profile",
        "sim_rev": "Baseline Weekly Store Revenue (HK$)",
        "sim_staff": "Baseline Shift Headcount",
        "sim_perish": "Perishable / Short-Shelf-Life SKU Share (%)",
        "sim_kpi_sales": "Predicted Sales Variance",
        "sim_kpi_rev": "Expected Weekly Revenue Delta",
        "sim_kpi_traffic": "Traffic",
        "sim_kpi_staff": "Recommended Shift Staff",
        "sim_kpi_staff_unit": "staff",
        "sim_kpi_baseline": "baseline",
        "sim_kpi_inv": "Inventory / Perishable Order",
        "sim_kpi_perish": "Perishables",
        "sim_playbook_label": "Operations Playbook",
        "sim_waterfall_title": "Predicted Sales Variance Decomposition (%)",
        "sim_waterfall_total": "Net Predicted Sales %",
        "sim_download": "Download Scenario Staffing & Inventory Plan (CSV)",
        "playbook_typhoon": (
            "Severe Weather Protocol: Activate T8+/Black Rainstorm skeleton roster, defer non-essential "
            "perishable deliveries by 24h, and prepare for post-storm pent-up replenishment surge."
        ),
        "playbook_leakage": (
            "Northbound Leakage Mitigation: Trim casual weekend part-time shifts, tighten fresh/perishable "
            "ordering to cut spoilage, and deploy HK-resident loyalty/staycation bundle promos."
        ),
        "playbook_surge": (
            "Inbound Surge Readiness: Add peak floor & Putonghua-speaking coverage, pull forward hero SKU "
            "replenishment by 48h, and activate WeChat Pay / AlipayHK tourist cross-sell bundles."
        ),
        "playbook_balanced": (
            "Balanced Demand Regime: Maintain baseline roster with flexible 2-hour staggered shift buffers "
            "and standard safety stock."
        ),
    },
    "zh_HK": {
        "page_title": "香港跨境人流與零售消費外流分析引擎",
        "sidebar_title": "🇭🇰 香港零售消費外流引擎",
        "sidebar_caption": "跨境人流追蹤、因果衝擊歸因及門市營運模擬器",
        "lang_button": "Switch to English",
        "badge_live_title": "數據模式：政府開放數據實時版",
        "badge_live_sub": "DATA.GOV.HK / 統計處 / 天文台",
        "badge_demo_title": "數據模式：校準離線示範快照",
        "badge_demo_sub": "與政府開放數據格式一致。執行 <code>make fetch-live</code> 即可切換至最新實時數據。",
        "analysis_window": "分析時段",
        "window_post": "全面通關後（2023年2月至今）",
        "window_full": "完整歷史數據（含疫情前基準）",
        "date_range": "每日出入境日期範圍",
        "ncpi_weights_md": (
            "**淨消費壓力指數 (NCPI) 權重（旅發局校準）**\n"
            "- 過夜訪港旅客：`+1.00`\n"
            "- 不過夜訪港旅客：`+0.28`\n"
            "- 北上香港居民（陸路／高鐵）：`-0.35`\n"
            "- 長途外遊香港居民（機場／海路）：`-0.65`"
        ),
        "tab_1": "1. 管理層摘要",
        "tab_2": "2. 口岸人流與北上雷達",
        "tab_3": "3. 因果衝擊實驗室",
        "tab_4": "4. 門市人手及庫存模擬器",
        "kpi_wknd_nb": "週末（五至日）日均北上港人（近90天）",
        "kpi_wknd_delta": "較前90天",
        "kpi_ncpi": "每日淨消費壓力指數 (NCPI)",
        "kpi_ncpi_pos": "淨入境消費順差",
        "kpi_ncpi_neg": "淨外流消費壓力",
        "kpi_offset": "旅客消費抵銷比率（近90天）",
        "kpi_offset_sub": "消費加權訪客 / 離港居民",
        "kpi_retail_rec": "零售總額相對2018–19年復甦率",
        "chart_retail_title": "結構性轉變：每月零售總額對比 2018–19 疫情前基準",
        "chart_retail_actual": "實際零售銷貨價值（百萬港元）",
        "chart_retail_bench": "2018–19 年同月疫情前基準",
        "chart_retail_y": "百萬港元",
        "chart_quad_title": "零售類別敏感度象限：北上外流 vs. 訪港旅客拉動",
        "chart_quad_x": "北上外流彈性（越負代表受北上消費影響越深）",
        "chart_quad_y": "加權入境旅客彈性（越高代表越依賴旅客消費）",
        "archetype_legend": "需求類型",
        "exec_insight": (
            "**核心洞察**：本地民生類別（**超級市場**、**食品、酒類飲品及煙草**）呈現顯著負向北上外流彈性，且訪港旅客抵銷作用有限；"
            "相反，**珠寶首飾、鐘錶及名貴禮物**與**藥物及化妝品**仍高度受惠於過夜訪客增長、內地黃金週及深圳「一簽多行」政策。"
        ),
        "chart_ncpi_title": "每日消費加權淨消費壓力指數 (NCPI) 及移動平均線",
        "chart_ncpi_raw": "每日原始 NCPI",
        "chart_ncpi_7d": "7日移動平均",
        "chart_ncpi_30d": "30日移動平均",
        "chart_ncpi_y": "消費加權淨客日數",
        "ivs_annotation": "2024年12月1日 恢復深圳「一簽多行」",
        "chart_cp_title": "主要出入境管制站份額變化（香港居民離境）",
        "chart_cp_y": "佔香港居民離境總人次百分比 (%)",
        "chart_hm_title": "星期別北上外流強度熱力圖（日均離境人次）",
        "chart_hm_x": "星期",
        "chart_hm_y": "年份",
        "chart_hm_color": "日均離境人次",
        "shock_header": "香港四大指標性因果衝擊案例分析（每日反事實推斷及中斷時間序列 ITS）",
        "shock_select": "選擇因果衝擊案例",
        "shock_actual": "期內日均實際值",
        "shock_cf": "反事實預測基準",
        "shock_eff": "日均因果效應（90% 信賴區間）",
        "shock_cum": "累計區間總影響",
        "shock_ci": "90% 反事實信賴區間",
        "shock_win": "衝擊視窗",
        "forest_title": "每月零售類別彈性森林圖（Newey-West HAC 90% 信賴區間）",
        "forest_nb": "北上外流彈性（HAC 90% CI）",
        "forest_vis": "入境旅客彈性（HAC 90% CI）",
        "forest_x": "雙對數彈性（人流每升 1% 帶動零售銷貨量變動 %）",
        "reg_expander": "檢視完整零售類別迴歸表（HAC OLS + RidgeCV）",
        "sim_title": "門市假期及天氣情景模擬器（What-If Planner）",
        "sim_caption": "將宏觀跨境人流彈性轉化為門市排班人手調整及鮮貨／庫存採購建議。",
        "sim_cat": "零售類別",
        "sim_period": "即將來臨的時段／假期類型",
        "sim_weather": "預測天氣情景",
        "sim_policy": "跨境簽注政策環境",
        "sim_store_hdr": "門市基準參數（可自訂）",
        "sim_rev": "門市基準每週營業額（港元）",
        "sim_staff": "基準每更人手（人）",
        "sim_perish": "鮮貨／短保質期貨品佔比 (%)",
        "sim_kpi_sales": "預測銷售額變幅",
        "sim_kpi_rev": "預期每週營業額影響",
        "sim_kpi_traffic": "人流預測",
        "sim_kpi_staff": "建議每更人手",
        "sim_kpi_staff_unit": "人",
        "sim_kpi_baseline": "基準",
        "sim_kpi_inv": "庫存／鮮貨訂貨調整",
        "sim_kpi_perish": "鮮貨調整",
        "sim_playbook_label": "營運執行建議",
        "sim_waterfall_title": "預測銷售額變幅拆解 (%)",
        "sim_waterfall_total": "淨預測銷售額 %",
        "sim_download": "下載門市人手及庫存模擬方案 (CSV)",
        "playbook_typhoon": (
            "惡劣天氣應變方案：啟動八號風球／黑雨精簡當值更表，延後非必要鮮貨送貨 24 小時，並預備風後補貨人流反彈。"
        ),
        "playbook_leakage": (
            "北上外流應對策略：縮減週末兼職更次、收緊生鮮及短保質期訂貨量以降低損耗，並推出本地會員留港消費優惠。"
        ),
        "playbook_surge": (
            "訪港人流高峰部署：增派前線及普通話銷售人手、提早 48 小時補足暢銷王牌 SKU，並啟動微信支付／AlipayHK 旅客組合優惠。"
        ),
        "playbook_balanced": (
            "平穩需求狀態：維持基準排班並預留 2 小時彈性錯峰更次，維持標準安全庫存水平。"
        ),
    },
}

CATEGORY_ZH: dict[str, str] = {
    "Supermarkets": "超級市場",
    "Food, Alcohol & Tobacco": "食品、酒類飲品及煙草",
    "Department Stores": "百貨公司",
    "Apparel & Footwear": "服裝及鞋類",
    "Consumer Durables & Electronics": "耐用消費品及電器",
    "Jewellery, Watches & Luxury": "珠寶首飾、鐘錶及名貴禮物",
    "Medicines & Cosmetics": "藥物及化妝品",
    "All Retail Outlets": "整體零售業",
}

ARCHETYPE_ZH: dict[str, str] = {
    "Local Necessity & F&B": "本地民生及餐飲",
    "Mixed Local / Discretionary": "本地及非必需消費",
    "Tourism-Levered": "旅客消費驅動",
    "Aggregate": "整體合計",
}

PERIOD_ZH: dict[str, str] = {
    "Regular Weekend (Fri-Sun)": "一般週末（五至日）",
    "3-Day HK Public Holiday Long Weekend": "香港三日公眾假期連假",
    "4-Day Easter / Ching Ming Exodus": "復活節／清明節四日長假北上潮",
    "Mainland Golden Week (Labour / National Day)": "內地黃金週（五一／國慶）",
    "Mega-Event Weekend (Kai Tak / Sevens / Fireworks)": "盛事週末（啟德體育園／七欖／煙花）",
}

WEATHER_ZH: dict[str, str] = {
    "Clear / Mild Weather": "天晴／溫和天氣",
    "Heavy Rain (>30mm / Amber-Red Warning)": "大雨（>30毫米／黃紅暴雨警告）",
    "Typhoon Signal No. 8+ / Black Rainstorm": "八號或以上烈風／黑色暴雨警告",
}

POLICY_ZH: dict[str, str] = {
    "Current Regime (Post-Dec 2024 Shenzhen Multiple-Entry IVS)": "現行政策（2024年12月恢復深圳「一簽多行」）",
    "Pre-Dec 2024 Baseline (Single-Entry Shenzhen IVS)": "2024年12月前基準（恢復一簽多行前）",
}

CHECKPOINT_ZH: dict[str, str] = {
    "Lo Wu": "羅湖",
    "Lok Ma Chau Spur Line": "落馬洲支線",
    "Shenzhen Bay": "深圳灣",
    "Express Rail Link West Kowloon": "高鐵西九龍站",
    "Heung Yuen Wai": "香園圍（蓮塘）",
    "Hong Kong-Zhuhai-Macao Bridge": "港珠澳大橋",
    "Lok Ma Chau": "落馬洲（皇崗）",
    "Airport": "香港國際機場",
    "Macau Ferry Terminal": "港澳碼頭",
    "China Ferry Terminal": "中國客運碼頭",
    "Kai Tak Cruise Terminal": "啟德郵輪碼頭",
}

SHOCK_ZH: dict[str, dict[str, str]] = {
    "easter_ching_ming_exodus": {
        "title": "復活節及清明節四日連假港人北上潮（2024年）",
        "metric_label": "陸路／高鐵北上離境香港居民人次",
        "narrative": "耶穌受難節、復活節及清明節相連假期觸發多日港人北上高峰，大量居民經羅湖、落馬洲支線、深圳灣及高鐵西九龍離港。",
    },
    "mainland_golden_week": {
        "title": "內地國慶黃金週訪港高峰（2024年10月）",
        "metric_label": "每日淨消費壓力指數 (NCPI)",
        "narrative": "內地黃金週訪客湧入令香港消費加權淨消費壓力指數 (NCPI) 短暫大幅轉正，顯著拉動珠寶、化妝品及核心旅遊區零售。",
    },
    "shenzhen_ivs_resumption": {
        "title": "恢復深圳居民「一簽多行」個人遊（2024年12月1日）",
        "metric_label": "每日內地訪客入境人次",
        "narrative": "2024年12月1日起恢復深圳戶籍居民赴港「一簽多行」個人遊簽注，令內地訪港日均人次出現持續的結構性上移。",
    },
    "severe_weather_t8_black_rain": {
        "title": "超強颱風蘇拉及世紀黑雨衝擊（2023年9月）",
        "metric_label": "每日訪港旅客總入境人次",
        "narrative": "超強颱風蘇拉（十號風球）緊接 9 月 7–8 日世紀黑色暴雨警告，同時重挫跨境通關人流及本地實體商場客流。",
    },
}

DECOMP_ZH: dict[str, str] = {
    "Northbound Leakage": "北上外流影響",
    "Long-Haul Outbound": "長途外遊影響",
    "Inbound Visitor Holiday": "假期旅客拉動",
    "Shenzhen IVS Policy": "一簽多行政策",
    "Weather Impact": "天氣衝擊",
    "Calendar Direct": "日曆效應",
}

DOW_ZH: dict[str, str] = {
    "Mon": "週一",
    "Tue": "週二",
    "Wed": "週三",
    "Thu": "週四",
    "Fri": "週五",
    "Sat": "週六",
    "Sun": "週日",
}


def t(key: str, lang: str = "en") -> str:
    """Lookup UI string by key for the selected language ('en' or 'zh_HK')."""
    table = UI_TEXT.get(lang, UI_TEXT["en"])
    return table.get(key, UI_TEXT["en"].get(key, key))


def translate_label(value: str, mapping: dict[str, str], lang: str = "en") -> str:
    if lang == "zh_HK":
        return mapping.get(value, value)
    return value


def localize_playbook(weather_scenario: str, predicted_sales_pct: float, lang: str = "en") -> str:
    if "Typhoon" in weather_scenario:
        return t("playbook_typhoon", lang)
    if predicted_sales_pct <= -6.0:
        return t("playbook_leakage", lang)
    if predicted_sales_pct >= 6.0:
        return t("playbook_surge", lang)
    return t("playbook_balanced", lang)
