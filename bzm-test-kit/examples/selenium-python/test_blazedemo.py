import unittest

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select


class TestBlazedemo(unittest.TestCase):
    def setUp(self):
        options = webdriver.ChromeOptions()
        options.add_argument("--no-sandbox")             # the engine has no root
        options.add_argument("--disable-dev-shm-usage")
        self.driver = webdriver.Chrome(options=options)
        self.driver.implicitly_wait(10)

    def tearDown(self):
        self.driver.quit()

    def test_find_flights(self):
        d = self.driver
        d.get("https://blazedemo.com/")
        Select(d.find_element(By.NAME, "fromPort")).select_by_visible_text("Paris")
        Select(d.find_element(By.NAME, "toPort")).select_by_visible_text("London")
        d.find_element(By.CSS_SELECTOR, "input[type=submit]").click()
        self.assertEqual(d.title, "BlazeDemo - reserve")
