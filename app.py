"""Routeur principal de Swiss Tourism Insights."""

import streamlit as st


st.set_page_config(
    page_title="Swiss Tourism Insights",
    page_icon="🇨🇭",
    layout="wide",
)

pages = [
    st.Page(
        "pages/Diagnostic.py",
        title="1. Diagnostic régional",
        default=True,
    ),
    st.Page(
        "pages/Analyse.py",
        title="2. Comparaison multi-régions",
    ),
    st.Page(
        "pages/Recommandations.py",
        title="3. Simulation & Pistes",
    ),
    st.Page(
        "pages/A_propos.py",
        title="4. Méthodologie & Sources",
    ),
]

navigation = st.navigation(pages, position="sidebar")
navigation.run()
