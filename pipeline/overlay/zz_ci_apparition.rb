# Chromium's sandbox cannot start in this agent container, and Apparition
# waits forever on a browser that exited. Loaded after the app spec support.
if ENV['CHROME_BIN'].to_s != ''
  Capybara.register_driver :apparition do |app|
    Capybara::Apparition::Driver.new(
      app,
      browser_options: { 'no-sandbox' => nil, 'disable-dev-shm-usage' => nil },
      timeout: 60
    )
  end
end
