from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
import re, time, random
import os

# ------------------------------------------------------------------------------
# main search function
# ------------------------------------------------------------------------------

def duckduckgo_search(query: str, max_results: int = 50, num_pages: int = 5) -> list[str]:
    """
    DuckDuckGo search using Selenium, preserving URL sanitization and deduplication.
    """
    def _sanitize_url(raw_url: str) -> str:
        url = raw_url.strip()
        if not re.match(r"^https?://", url, re.IGNORECASE):
            return ""
        if re.search(r"\.(png|jpe?g|gif|pdf|docx?|pptx?|zip)(\?|$)", url, re.I):
            return ""
        url = url.replace("http://", "https://", 1)
        url = re.sub(r"(\?|&)(utm_[^=]+|fbclid|gclid)=[^&]+", "", url, flags=re.I)
        return url.rstrip("?#&")

    # Setup headless browser
    options = Options()
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--headless")

    # Set path to your local chromedriver
    service = Service(ChromeDriverManager().install())

    driver = webdriver.Chrome(service=service, options=options)
    driver.get("https://duckduckgo.com/")

    try:
        WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.NAME, "q")))
        search_box = driver.find_element(By.NAME, "q")
        search_box.send_keys(query)
        search_box.send_keys(Keys.RETURN)
        time.sleep(2)
    except Exception as e:
        driver.quit()
        raise RuntimeError(f"Search input failed: {e}")

    urls = set()
    current_page = 1

    while current_page <= num_pages and len(urls) < max_results:
        try:
            results = driver.find_elements(By.CSS_SELECTOR, "a[data-testid='result-title-a']")
            for result in results:
                href = result.get_attribute("href")
                clean = _sanitize_url(href)
                if clean:
                    urls.add(clean)

            if len(urls) >= max_results:
                break

            more_btn = WebDriverWait(driver, 3).until(
                EC.element_to_be_clickable((By.ID, "more-results"))
            )
            more_btn.click()
            time.sleep(random.uniform(1, 2))
            current_page += 1
        except:
            break

    driver.quit()
    return sorted(urls)[:max_results]