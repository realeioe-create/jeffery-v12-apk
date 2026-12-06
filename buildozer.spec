[app]
title = Jeffery V12 Bot
package.name = jefferyv12
package.domain = org.jefferybot
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json,csv
version = 1.2.0

requirements = python3,kivy,requests,urllib3,certifi,charset-normalizer,idna,cryptography,pyjwt,polymarket-us,pyjnius

icon.filename = %(source.dir)s/icon.png
orientation = portrait
fullscreen = 0

android.permissions = INTERNET,ACCESS_NETWORK_STATE,WAKE_LOCK
android.api = 33
android.minapi = 24
android.build_tools_version = 34.0.0
android.accept_sdk_license = true
android.archs = arm64-v8a
android.allow_backup = True

[buildozer]
log_level = 2
warn_on_root = 0
