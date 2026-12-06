from bs4 import BeautifulSoup


def parse_html(html):
    if not isinstance(html, str):
        raise ValueError("HTML content must be text.")
    return BeautifulSoup(html, "html.parser")
