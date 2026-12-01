# Headless Chrome in this Jenkins image. Loaded after the app driver helper.
if ENV['CHROME_BIN'].to_s != ''
  Capybara.register_driver :headless do |app|
    options = Selenium::WebDriver::Chrome::Options.new
    options.binary = ENV.fetch('CHROME_BIN')
    options.add_argument('--headless=new')
    options.add_argument('--disable-gpu')
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-dev-shm-usage')
    options.add_argument('--window-size=1920,1080')
    Capybara::Selenium::Driver.new(app, browser: :chrome, options: options)
  end
end
