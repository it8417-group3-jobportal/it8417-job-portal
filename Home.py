"""
IT8417 Job Portal: the start file of the dashboard.

    streamlit run Home.py

It builds the side menu (brand, sections, page links with icons and the Show queries switch)
and opens the chosen page.
The pages themselves are in the app_pages/ folder; the menu is listed in app/ui.py (PAGES).
A page only appears in the menu when its file exists.
"""
from pathlib import Path

import streamlit as st

from app import ui

st.set_page_config(page_title="IT8417 Job Portal", page_icon=":material/work:", layout="wide")
# an unexpected error shows only its type on the page, never the code around it (the details go to the log)
st.set_option("client.showErrorDetails", "type")

HERE = Path(__file__).resolve().parent
# section -> its pages; a page whose file is missing is left out, and so is an empty section
pages = {section: [st.Page(path, title=title, icon=icon, url_path=address or None, default=not address)
                   for path, title, icon, address in items if (HERE / path).exists()]
         for section, items in ui.PAGES.items()}
pages = {section: items for section, items in pages.items() if items}
current = st.navigation(pages, position="hidden")     # hidden: ui.side_menu() draws our own menu
ui.side_menu(pages, current)
current.run()                                          # draw the chosen page
