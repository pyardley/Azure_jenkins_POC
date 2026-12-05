# Headless Chrome in this Jenkins image. Loaded after the app driver helper.
if ENV['CHROME_BIN'].to_s != ''
  Capybara.register_driver :chrome_headless do |app|
    options = Selenium::WebDriver::Chrome::Options.new
    options.binary = ENV.fetch('CHROME_BIN')
    options.add_argument('--headless=new')
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-gpu')
    options.add_argument('--disable-dev-shm-usage')
    options.add_argument('--window-size=1920,1080')
    options.add_option('goog:loggingPrefs', { browser: 'ALL' })
    service = Selenium::WebDriver::Service.chrome(path: ENV.fetch('CHROMEDRIVER_BIN', nil))
    Capybara::Selenium::Driver.new(app, browser: :chrome, options: options, service: service)
  end
end
