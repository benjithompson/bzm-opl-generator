*** Settings ***
Library    SeleniumLibrary

*** Test Cases ***
Find Flights
    Open Browser    https://blazedemo.com/    chrome    options=add_argument("--no-sandbox")
    Select From List By Label    name:fromPort    Paris
    Select From List By Label    name:toPort    London
    Click Button    Find Flights
    Title Should Be    BlazeDemo - reserve
    [Teardown]    Close Browser
