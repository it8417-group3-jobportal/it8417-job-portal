"""
IT8417 Job Portal: the start file of the dashboard.

    streamlit run Home.py

It builds the side menu (brand, sections and page links with icons) and opens the chosen page.
The pages themselves are in the app_pages/ folder; the menu is listed in app/ui.py (PAGES).
A page only appears in the menu when its file exists.
"""
from pathlib import Path

import streamlit as st

from app import ui

st.set_page_config(page_title="IT8417 Job Portal", page_icon=":material/work:", layout="wide")

HERE = Path(__file__).resolve().parent
pages = {section: [st.Page(path, title=title, icon=icon, url_path=address or None, default=not address)
                   for path, title, icon, address in items if (HERE / path).exists()]
         for section, items in ui.PAGES.items()}
pages = {section: items for section, items in pages.items() if items}
current = st.navigation(pages, position="hidden")
ui.side_menu(pages, current)
current.run()
