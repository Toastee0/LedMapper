/*
 * LED Strip Web Server for XIAO ESP32C6
 * 
 * Controls WS2812B LED strip via web interface
 * Hardware:
 *   - WS2812 Data: D0
 *   - Button: D3
 */

#include <WiFi.h>
#include <NetworkClient.h>
#include <WebServer.h>
#include <ESPmDNS.h>
#include <ArduinoOTA.h>
#include <FastLED.h>
#include <PubSubClient.h>

// WiFi credentials
const char *ssid = "zoomynet";
const char *password = "zombiefood";
const char *hostname = "ledstrip";

// MQTT Configuration
const char *mqtt_server = "192.168.2.1";  // Change to your MQTT broker IP
const int mqtt_port = 1883;
const char *mqtt_user = "";  // Leave empty if no authentication
const char *mqtt_pass = "";
const char *mqtt_client_id = "ledstrip_esp32c6";

// MQTT Topics
const char *topic_mode = "ledstrip/mode";
const char *topic_color = "ledstrip/color";
const char *topic_brightness = "ledstrip/brightness";
const char *topic_speed = "ledstrip/speed";
const char *topic_status = "ledstrip/status";
const char *topic_command = "ledstrip/command";

// LED Strip Configuration
#define DATA_PIN D0
#define NUM_LEDS 1024
#define BRIGHTNESS 50

// Button Configuration
#define BUTTON_PIN D3

// Create objects
WebServer server(80);
WiFiClient espClient;
PubSubClient mqtt(espClient);
CRGB leds[NUM_LEDS];

// LED control variables
String currentMode = "off";
uint8_t currentR = 255, currentG = 0, currentB = 0;  // RGB components
int currentSpeed = 50;
bool ledStripActive = false;
unsigned long lastUpdate = 0;
int animationStep = 0;

// Button state
bool lastButtonState = HIGH;
unsigned long buttonPressTime = 0;
unsigned long lastButtonReleaseTime = 0;
bool buttonPressed = false;
int currentBrightnessLevel = 1; // 0=25, 1=85, 2=170, 3=255
const int brightnessLevels[] = {25, 85, 170, 255};
int currentAnimationIndex = 0;
const String animationModes[] = {"solid", "rainbow", "rainbowcycle", "colorwipe", "theaterchase", "cylon", "pulse", "twinkle", "fire", "confetti", "juggle", "bpm"};
const int numAnimations = 12;

void mqttCallback(char* topic, byte* payload, unsigned int length) {
  String message = "";
  for (unsigned int i = 0; i < length; i++) {
    message += (char)payload[i];
  }
  
  Serial.print("MQTT [");
  Serial.print(topic);
  Serial.print("]: ");
  Serial.println(message);
  
  // Handle mode changes
  if (strcmp(topic, topic_mode) == 0) {
    currentMode = message;
    ledStripActive = (message != "off");
    animationStep = 0;
    if (ledStripActive) {
      // Find animation index for button cycling
      for (int i = 0; i < numAnimations; i++) {
        if (animationModes[i] == currentMode) {
          currentAnimationIndex = i;
          break;
        }
      }
    }
  }
  // Handle color changes (hex format: RRGGBB)
  else if (strcmp(topic, topic_color) == 0) {
    long colorValue = strtol(message.c_str(), NULL, 16);
    currentR = (colorValue >> 16) & 0xFF;
    currentG = (colorValue >> 8) & 0xFF;
    currentB = colorValue & 0xFF;
  }
  // Handle brightness (0-255)
  else if (strcmp(topic, topic_brightness) == 0) {
    int brightness = message.toInt();
    if (brightness >= 0 && brightness <= 255) {
      FastLED.setBrightness(brightness);
    }
  }
  // Handle speed (1-100)
  else if (strcmp(topic, topic_speed) == 0) {
    int speed = message.toInt();
    if (speed >= 1 && speed <= 100) {
      currentSpeed = speed;
    }
  }
  // Handle commands (on/off/toggle)
  else if (strcmp(topic, topic_command) == 0) {
    if (message == "on") {
      ledStripActive = true;
      if (currentMode == "off") currentMode = "solid";
    } else if (message == "off") {
      ledStripActive = false;
      currentMode = "off";
      FastLED.clear();
      FastLED.show();
    } else if (message == "toggle") {
      ledStripActive = !ledStripActive;
      if (!ledStripActive) {
        currentMode = "off";
        FastLED.clear();
        FastLED.show();
      } else if (currentMode == "off") {
        currentMode = "solid";
      }
    }
  }
}

void mqttReconnect() {
  if (!mqtt.connected()) {
    Serial.print("Connecting to MQTT...");
    if (mqtt.connect(mqtt_client_id, mqtt_user, mqtt_pass)) {
      Serial.println("connected!");
      // Subscribe to topics
      mqtt.subscribe(topic_mode);
      mqtt.subscribe(topic_color);
      mqtt.subscribe(topic_brightness);
      mqtt.subscribe(topic_speed);
      mqtt.subscribe(topic_command);
      // Publish online status
      mqtt.publish(topic_status, "online");
    } else {
      Serial.print("failed, rc=");
      Serial.println(mqtt.state());
    }
  }
}

void setup() {
  Serial.begin(115200);
  
  // Initialize button
  pinMode(BUTTON_PIN, INPUT);
  
  // Initialize LED strip
  Serial.println("Initializing LED strip...");
  FastLED.addLeds<WS2812, DATA_PIN, RGB>(leds, NUM_LEDS);
  FastLED.setBrightness(BRIGHTNESS);
  
  // Startup test - flash red briefly to confirm strip works
  fill_solid(leds, NUM_LEDS, CRGB::Red);
  FastLED.show();
  Serial.println("LED strip initialized - showing red test pattern");
  delay(500);
  
  // Set default state to ON with solid red
  currentMode = "solid";
  ledStripActive = true;
  currentR = 255;
  currentG = 0;
  currentB = 0;
  Serial.println("LEDs set to default ON state (solid red)");
  
  // Connect to WiFi
  Serial.println();
  Serial.print("Connecting to ");
  Serial.println(ssid);
  
  WiFi.mode(WIFI_STA);
  WiFi.begin(ssid, password);
  
  // Wait for connection
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  
  Serial.println("");
  Serial.println("WiFi connected!");
  Serial.print("IP address: ");
  Serial.println(WiFi.localIP());
  
  // Start mDNS
  if (MDNS.begin(hostname)) {
    Serial.print("MDNS responder started: http://");
    Serial.print(hostname);
    Serial.println(".local");
  }
  
  // Configure OTA updates
  ArduinoOTA.setHostname(hostname);
  ArduinoOTA.setPassword("ledupdate");  // Set OTA password
  
  ArduinoOTA.onStart([]() {
    // Turn off LEDs during update
    FastLED.clear();
    FastLED.show();
  });
  
  ArduinoOTA.onEnd([]() {
    // Flash green on success
    fill_solid(leds, NUM_LEDS, CRGB::Green);
    FastLED.show();
    delay(500);
  });
  
  ArduinoOTA.onProgress([](unsigned int progress, unsigned int total) {
    // Show progress on LED strip
    int progressLED = (progress * NUM_LEDS) / total;
    FastLED.clear();
    for (int i = 0; i < progressLED; i++) {
      leds[i] = CRGB::Blue;
    }
    FastLED.show();
  });
  
  ArduinoOTA.onError([](ota_error_t error) {
    // Flash red on error
    fill_solid(leds, NUM_LEDS, CRGB::Red);
    FastLED.show();
    delay(1000);
  });
  
  ArduinoOTA.begin();
  Serial.println("OTA Ready - Password: ledupdate");
  
  // Setup MQTT
  mqtt.setServer(mqtt_server, mqtt_port);
  mqtt.setCallback(mqttCallback);
  Serial.print("MQTT configured for broker: ");
  Serial.println(mqtt_server);
  
  // Configure web server routes
  server.on("/", handleRoot);
  server.on("/control", handleControl);
  server.on("/status", handleStatus);
  server.on("/led/single", handleLEDSingle);
  server.on("/led/clear", handleLEDClear);
  server.on("/led/test", handleLEDTest);
  server.onNotFound(handleNotFound);

  server.begin();
  Serial.println("HTTP server started");
}

void loop() {
  ArduinoOTA.handle();
  server.handleClient();
  
  // Handle MQTT
  if (!mqtt.connected()) {
    mqttReconnect();
  }
  mqtt.loop();
  
  checkButton();
  updateLEDs();
  delay(2);
}

void handleRoot() {
  String html = R"rawliteral(
<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>LED Strip Controller</title>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: 'Segoe UI', Tahoma, sans-serif;
      background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
      min-height: 100vh;
      padding: 20px;
    }
    .container {
      max-width: 800px;
      margin: 0 auto;
      background: rgba(255,255,255,0.95);
      border-radius: 20px;
      padding: 30px;
      box-shadow: 0 20px 60px rgba(0,0,0,0.3);
    }
    h1 {
      text-align: center;
      color: #667eea;
      margin-bottom: 10px;
      font-size: 2.5em;
    }
    .status {
      text-align: center;
      padding: 15px;
      margin-bottom: 25px;
      background: linear-gradient(135deg, #667eea, #764ba2);
      color: white;
      border-radius: 10px;
      font-size: 1.1em;
    }
    .section-title {
      font-size: 1.3em;
      color: #333;
      margin: 25px 0 15px 0;
      padding-bottom: 8px;
      border-bottom: 2px solid #667eea;
    }
    .modes-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
      gap: 12px;
      margin-bottom: 20px;
    }
    .mode-btn {
      padding: 20px 15px;
      border: none;
      border-radius: 12px;
      font-size: 1em;
      font-weight: 600;
      cursor: pointer;
      transition: all 0.3s;
      background: white;
      border: 3px solid #e0e0e0;
      color: #333;
    }
    .mode-btn:hover {
      transform: translateY(-2px);
      box-shadow: 0 5px 15px rgba(0,0,0,0.2);
    }
    .mode-btn.active {
      border-color: #667eea;
      background: linear-gradient(135deg, #667eea, #764ba2);
      color: white;
    }
    .control-group {
      margin: 20px 0;
      padding: 20px;
      background: #f8f9fa;
      border-radius: 12px;
    }
    label {
      display: block;
      margin-bottom: 10px;
      color: #333;
      font-weight: 600;
      font-size: 1.1em;
    }
    .value-display {
      float: right;
      color: #667eea;
      font-weight: bold;
    }
    input[type="color"] {
      width: 100%;
      height: 60px;
      border: 3px solid #e0e0e0;
      border-radius: 10px;
      cursor: pointer;
    }
    input[type="range"] {
      width: 100%;
      height: 8px;
      border-radius: 5px;
      background: #e0e0e0;
      outline: none;
      -webkit-appearance: none;
    }
    input[type="range"]::-webkit-slider-thumb {
      -webkit-appearance: none;
      appearance: none;
      width: 24px;
      height: 24px;
      border-radius: 50%;
      background: #667eea;
      cursor: pointer;
    }
    input[type="range"]::-moz-range-thumb {
      width: 24px;
      height: 24px;
      border-radius: 50%;
      background: #667eea;
      cursor: pointer;
      border: none;
    }
    .btn-off {
      width: 100%;
      padding: 18px;
      margin-top: 20px;
      border: none;
      border-radius: 12px;
      font-size: 1.2em;
      font-weight: bold;
      cursor: pointer;
      background: #e74c3c;
      color: white;
      transition: all 0.3s;
    }
    .btn-off:hover {
      background: #c0392b;
      transform: translateY(-2px);
    }
  </style>
</head>
<body>
  <div class="container">
    <h1>🎨 LED Controller</h1>
    
    <div class="status">
      <div><strong>Mode:</strong> <span id="statusMode">Loading...</span></div>
      <div><strong>Status:</strong> <span id="statusActive">...</span></div>
    </div>
    
    <div class="section-title">🌈 Animation Modes</div>
    <div class="modes-grid">
      <button class="mode-btn" onclick="setMode('solid')">🎨 Solid</button>
      <button class="mode-btn" onclick="setMode('rainbow')">🌈 Rainbow</button>
      <button class="mode-btn" onclick="setMode('rainbowcycle')">🔄 Rainbow Cycle</button>
      <button class="mode-btn" onclick="setMode('colorwipe')">📊 Color Wipe</button>
      <button class="mode-btn" onclick="setMode('theaterchase')">🎭 Theater Chase</button>
      <button class="mode-btn" onclick="setMode('cylon')">👁️ Cylon</button>
      <button class="mode-btn" onclick="setMode('pulse')">💓 Pulse</button>
      <button class="mode-btn" onclick="setMode('twinkle')">✨ Twinkle</button>
      <button class="mode-btn" onclick="setMode('fire')">🔥 Fire</button>
      <button class="mode-btn" onclick="setMode('confetti')">🎊 Confetti</button>
      <button class="mode-btn" onclick="setMode('juggle')">🤹 Juggle</button>
      <button class="mode-btn" onclick="setMode('bpm')">🎵 BPM</button>
    </div>
    
    <div class="section-title">🎨 Color</div>
    <div class="control-group">
      <input type="color" id="color" value="#ff0000" onchange="applyColor()">
    </div>
    
    <div class="section-title">⚡ Speed</div>
    <div class="control-group">
      <label>Speed: <span class="value-display" id="speedValue">50</span></label>
      <input type="range" id="speed" min="1" max="100" value="50" oninput="updateSpeed()">
    </div>
    
    <div class="section-title">💡 Brightness</div>
    <div class="control-group">
      <label>Brightness: <span class="value-display" id="brightnessValue">50</span></label>
      <input type="range" id="brightness" min="1" max="255" value="50" oninput="updateBrightness()">
    </div>
    
    <button class="btn-off" onclick="turnOff()">⚫ Turn Off</button>
  </div>
  
  <script>
    let currentMode = 'solid';
    
    function updateStatus() {
      fetch('/status')
        .then(response => response.json())
        .then(data => {
          document.getElementById('statusMode').textContent = data.mode;
          document.getElementById('statusActive').textContent = data.active;
          currentMode = data.mode;
          updateActiveButton();
        });
    }
    
    function updateActiveButton() {
      document.querySelectorAll('.mode-btn').forEach(btn => {
        btn.classList.remove('active');
      });
    }
    
    function setMode(mode) {
      const color = document.getElementById('color').value.substring(1);
      const speed = document.getElementById('speed').value;
      const brightness = document.getElementById('brightness').value;
      
      fetch('/control?mode=' + mode + '&color=' + color + '&speed=' + speed + '&brightness=' + brightness)
        .then(() => updateStatus());
    }
    
    function applyColor() {
      const color = document.getElementById('color').value.substring(1);
      fetch('/control?color=' + color).then(() => updateStatus());
    }
    
    function updateSpeed() {
      const speed = document.getElementById('speed').value;
      document.getElementById('speedValue').textContent = speed;
      fetch('/control?speed=' + speed);
    }
    
    function updateBrightness() {
      const brightness = document.getElementById('brightness').value;
      document.getElementById('brightnessValue').textContent = brightness;
      fetch('/control?brightness=' + brightness);
    }
    
    function turnOff() {
      fetch('/control?mode=off').then(() => updateStatus());
    }
    
    setInterval(updateStatus, 2000);
    updateStatus();
  </script>
</body>
</html>
)rawliteral";

  server.send(200, "text/html", html);
}

void handleControl() {
  if (server.hasArg("mode")) {
    currentMode = server.arg("mode");
    animationStep = 0;
    lastUpdate = 0;
    Serial.print("Mode changed to: ");
    Serial.println(currentMode);
  }
  
  if (server.hasArg("color")) {
    String colorStr = server.arg("color");
    long colorValue = strtol(colorStr.c_str(), NULL, 16);
    // Convert hex RGB values
    currentR = (colorValue >> 16) & 0xFF;
    currentG = (colorValue >> 8) & 0xFF;
    currentB = colorValue & 0xFF;
    Serial.print("Color set to RGB: ");
    Serial.print(currentR); Serial.print(","); Serial.print(currentG); Serial.print(","); Serial.println(currentB);
  }
  
  if (server.hasArg("speed")) {
    currentSpeed = server.arg("speed").toInt();
    Serial.print("Speed set to: ");
    Serial.println(currentSpeed);
  }
  
  if (server.hasArg("brightness")) {
    int brightness = server.arg("brightness").toInt();
    FastLED.setBrightness(brightness);
    Serial.print("Brightness set to: ");
    Serial.println(brightness);
  }
  
  if (currentMode == "off") {
    ledStripActive = false;
    FastLED.clear();
    FastLED.show();
    Serial.println("LEDs turned OFF");
  } else {
    ledStripActive = true;
    Serial.println("LEDs turned ON");
    // Force immediate update for solid color mode
    if (currentMode == "solid") {
      fill_solid(leds, NUM_LEDS, CRGB(currentR, currentG, currentB));
      FastLED.show();
      Serial.print("Solid color applied immediately - RGB: ");
      Serial.print(currentR); Serial.print(","); Serial.print(currentG); Serial.print(","); Serial.println(currentB);
      Serial.print("Brightness: ");
      Serial.println(FastLED.getBrightness());
    }
  }
  
  server.send(200, "text/plain", "OK");
}

void handleStatus() {
  String json = "{";
  json += "\"mode\":\"" + currentMode + "\",";
  json += "\"active\":\"" + String(ledStripActive ? "ON" : "OFF") + "\",";
  json += "\"speed\":" + String(currentSpeed) + ",";
  json += "\"brightness\":" + String(FastLED.getBrightness());
  json += "}";
  
  server.send(200, "application/json", json);
}

void handleNotFound() {
  String message = "File Not Found\n\n";
  message += "URI: " + server.uri() + "\n";
  message += "Method: " + String((server.method() == HTTP_GET) ? "GET" : "POST") + "\n";
  server.send(404, "text/plain", message);
}

// LED Mapping Control Endpoints

void handleLEDSingle() {
  // Turn on a single LED at specified index with specified color
  // Usage: /led/single?index=N&r=R&g=G&b=B
  // Example: /led/single?index=0&r=255&g=255&b=255 (turn on first LED white)

  if (!server.hasArg("index")) {
    server.send(400, "application/json", "{\"error\":\"Missing index parameter\"}");
    return;
  }

  int index = server.arg("index").toInt();

  // Bounds check
  if (index < 0 || index >= NUM_LEDS) {
    String json = "{\"error\":\"Index out of range\",\"max_leds\":" + String(NUM_LEDS) + "}";
    server.send(400, "application/json", json);
    return;
  }

  // Get RGB values (default to white if not specified)
  int r = server.hasArg("r") ? server.arg("r").toInt() : 255;
  int g = server.hasArg("g") ? server.arg("g").toInt() : 255;
  int b = server.hasArg("b") ? server.arg("b").toInt() : 255;

  // Clamp RGB values to 0-255
  r = constrain(r, 0, 255);
  g = constrain(g, 0, 255);
  b = constrain(b, 0, 255);

  // Clear all LEDs first
  FastLED.clear();

  // Set the single LED
  leds[index] = CRGB(r, g, b);
  FastLED.show();

  // Disable animation mode to prevent interference
  ledStripActive = false;
  currentMode = "mapping";

  Serial.print("LED Mapping: LED ");
  Serial.print(index);
  Serial.print(" set to RGB(");
  Serial.print(r); Serial.print(",");
  Serial.print(g); Serial.print(",");
  Serial.print(b); Serial.println(")");

  String json = "{\"success\":true,\"index\":" + String(index) +
                ",\"r\":" + String(r) +
                ",\"g\":" + String(g) +
                ",\"b\":" + String(b) + "}";
  server.send(200, "application/json", json);
}

void handleLEDClear() {
  // Clear all LEDs
  // Usage: /led/clear

  FastLED.clear();
  FastLED.show();

  ledStripActive = false;
  currentMode = "off";

  Serial.println("LED Mapping: All LEDs cleared");

  server.send(200, "application/json", "{\"success\":true,\"message\":\"All LEDs cleared\"}");
}

void handleLEDTest() {
  // Test mode - light LEDs sequentially for mapping verification
  // Usage: /led/test?count=N&delay=MS&r=R&g=G&b=B
  // Example: /led/test?count=10&delay=500 (test first 10 LEDs, 500ms each)

  int count = server.hasArg("count") ? server.arg("count").toInt() : NUM_LEDS;
  int delayMs = server.hasArg("delay") ? server.arg("delay").toInt() : 200;
  int r = server.hasArg("r") ? server.arg("r").toInt() : 255;
  int g = server.hasArg("g") ? server.arg("g").toInt() : 255;
  int b = server.hasArg("b") ? server.arg("b").toInt() : 255;

  // Bounds check
  count = constrain(count, 1, NUM_LEDS);
  delayMs = constrain(delayMs, 10, 5000);
  r = constrain(r, 0, 255);
  g = constrain(g, 0, 255);
  b = constrain(b, 0, 255);

  ledStripActive = false;
  currentMode = "mapping";

  Serial.print("LED Mapping: Test mode - ");
  Serial.print(count);
  Serial.println(" LEDs");

  // Send response immediately (non-blocking)
  String json = "{\"success\":true,\"message\":\"Testing " + String(count) + " LEDs\"}";
  server.send(200, "application/json", json);

  // Note: This blocks the web server during testing
  // For production, consider making this async
  for (int i = 0; i < count; i++) {
    FastLED.clear();
    leds[i] = CRGB(r, g, b);
    FastLED.show();
    delay(delayMs);
  }

  FastLED.clear();
  FastLED.show();

  Serial.println("LED Mapping: Test complete");
}

void checkButton() {
  bool reading = digitalRead(BUTTON_PIN);
  unsigned long currentTime = millis();
  
  // Detect button press (HIGH to LOW transition)
  if (reading == LOW && lastButtonState == HIGH) {
    buttonPressTime = currentTime;
    buttonPressed = true;
  }
  
  // Detect button release (LOW to HIGH transition)
  if (reading == HIGH && lastButtonState == LOW && buttonPressed) {
    unsigned long pressDuration = currentTime - buttonPressTime;
    unsigned long timeSinceLastRelease = currentTime - lastButtonReleaseTime;
    
    // Long press (>1000ms): Toggle on/off
    if (pressDuration >= 1000) {
      ledStripActive = !ledStripActive;
      if (!ledStripActive) {
        currentMode = "off";
        FastLED.clear();
        FastLED.show();
        Serial.println("Button: LONG PRESS - LEDs OFF");
      } else {
        currentMode = animationModes[currentAnimationIndex];
        Serial.print("Button: LONG PRESS - LEDs ON - Mode: ");
        Serial.println(currentMode);
      }
    }
    // Double tap (<100ms between releases): Change brightness
    else if (timeSinceLastRelease < 100) {
      currentBrightnessLevel = (currentBrightnessLevel + 1) % 4;
      FastLED.setBrightness(brightnessLevels[currentBrightnessLevel]);
      FastLED.show();
      Serial.print("Button: DOUBLE TAP - Brightness: ");
      Serial.println(brightnessLevels[currentBrightnessLevel]);
    }
    // Short press: Next animation
    else {
      currentAnimationIndex = (currentAnimationIndex + 1) % numAnimations;
      currentMode = animationModes[currentAnimationIndex];
      ledStripActive = true;
      animationStep = 0;
      Serial.print("Button: SHORT PRESS - Animation: ");
      Serial.println(currentMode);
    }
    
    lastButtonReleaseTime = currentTime;
    buttonPressed = false;
    delay(50); // Debounce
  }
  
  lastButtonState = reading;
}

void updateLEDs() {
  if (!ledStripActive || currentMode == "off") {
    return;
  }
  
  unsigned long currentTime = millis();
  unsigned long interval = map(currentSpeed, 1, 100, 200, 10);
  
  if (currentTime - lastUpdate < interval) {
    return;
  }
  lastUpdate = currentTime;
  
  if (currentMode == "solid") {
    // Solid mode is handled in handleControl() for immediate response
    return;
  }
  else if (currentMode == "rainbow") {
    uint8_t baseHue = animationStep;
    // Calculate hue offset from user color
    uint8_t userHue = rgb2hsv_approximate(CRGB(currentR, currentG, currentB)).hue;
    for (int i = 0; i < NUM_LEDS; i++) {
      leds[i] = CHSV(baseHue + userHue + (i * 255 / NUM_LEDS), 255, 255);
    }
    FastLED.show();
    animationStep++;
  }
  else if (currentMode == "colorwipe") {
    leds[animationStep % NUM_LEDS] = CRGB(currentR, currentG, currentB);
    FastLED.show();
    animationStep++;
    if (animationStep >= NUM_LEDS) {
      animationStep = 0;
      FastLED.clear();
    }
  }
  else if (currentMode == "theaterchase") {
    FastLED.clear();
    for (int i = animationStep % 3; i < NUM_LEDS; i += 3) {
      leds[i] = CRGB(currentR, currentG, currentB);
    }
    FastLED.show();
    animationStep++;
  }
  else if (currentMode == "pulse") {
    int brightness = (sin(animationStep * 0.05) + 1) * 127.5;
    CRGB pulseColor = CRGB(
      (currentR * brightness) / 255,
      (currentG * brightness) / 255,
      (currentB * brightness) / 255
    );
    fill_solid(leds, NUM_LEDS, pulseColor);
    FastLED.show();
    animationStep++;
  }
  else if (currentMode == "rainbowcycle") {
    uint8_t userHue = rgb2hsv_approximate(CRGB(currentR, currentG, currentB)).hue;
    for (int i = 0; i < NUM_LEDS; i++) {
      leds[i] = CHSV(((i * 256 / NUM_LEDS) + animationStep + userHue) & 255, 255, 255);
    }
    FastLED.show();
    animationStep++;
  }
  else if (currentMode == "cylon") {
    static int pos = 0;
    static int dir = 1;
    fadeToBlackBy(leds, NUM_LEDS, 20);
    leds[pos] = CRGB(currentR, currentG, currentB);
    pos += dir;
    if (pos >= NUM_LEDS - 1 || pos <= 0) dir = -dir;
    FastLED.show();
  }
  else if (currentMode == "twinkle") {
    if (random8() < 80) {
      leds[random16(NUM_LEDS)] = CRGB(currentR, currentG, currentB);
    }
    fadeToBlackBy(leds, NUM_LEDS, 32);
    FastLED.show();
  }
  else if (currentMode == "fire") {
    // Fire effect with user color influence
    uint8_t userHue = rgb2hsv_approximate(CRGB(currentR, currentG, currentB)).hue;
    for (int i = 0; i < NUM_LEDS; i++) {
      uint8_t fireHue = random8(0, 30); // Red/orange range
      uint8_t blendedHue = (fireHue + userHue) / 2; // Blend fire with user color
      leds[i] = CHSV(blendedHue, 255, random8(128, 255));
    }
    FastLED.show();
  }
  else if (currentMode == "confetti") {
    fadeToBlackBy(leds, NUM_LEDS, 10);
    int pos = random16(NUM_LEDS);
    // Use user color with slight random hue variation
    uint8_t userHue = rgb2hsv_approximate(CRGB(currentR, currentG, currentB)).hue;
    leds[pos] += CHSV(userHue + random8(64) - 32, 200, 255); // +/- 32 hue variation
    FastLED.show();
  }
  else if (currentMode == "juggle") {
    fadeToBlackBy(leds, NUM_LEDS, 20);
    uint8_t userHue = rgb2hsv_approximate(CRGB(currentR, currentG, currentB)).hue;
    for (int i = 0; i < 4; i++) {
      leds[beatsin16(i + 7, 0, NUM_LEDS - 1)] |= CHSV(userHue + (i * 64), 200, 255);
    }
    FastLED.show();
    animationStep++;
  }
  else if (currentMode == "bpm") {
    uint8_t beat = beatsin8(62, 64, 255);
    uint8_t userHue = rgb2hsv_approximate(CRGB(currentR, currentG, currentB)).hue;
    for (int i = 0; i < NUM_LEDS; i++) {
      leds[i] = CHSV(userHue + (i * 2), 255, beat);
    }
    FastLED.show();
    animationStep++;
  }
}
