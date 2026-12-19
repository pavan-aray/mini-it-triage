ARTICLES = {
    "vpn-guide": {
        "title": "VPN Troubleshooting",
        "text": (
            "If your VPN connection drops after the laptop sleeps, "
            "the OS is killing the tunnel to save power."
            "On macOS, open System Settings → Battery → Options and "
            "disable 'Prevent automatic sleeping on power adapter'. "
            "On Windows, go to Power Settings → Change plan settings → "
            "Change advanced power settings → Wireless Adapter Settings → "
            "set to Maximum Performance. "
            "Also verify the VPN client (cisco connect) is set to 'Reconnect on wake' "
            "in its preferences. If the problem persists, update the "
            "VPN client to the latest version and restart the service."
        ),
    },
    "printer-setup": {
        "title": "Printer Setup & Errors",
        "text": (
            "To connect a network printer, open the printer's web "
            "interface at its IP address (usually 192.168.1.x). "
            "If the printer shows 'Offline' in the OS, check that "
            "the USB cable is seated or the Wi-Fi SSID matches. "
            "For 'Paper Jam' errors, open the rear access panel and "
            "remove any torn paper. Run the built-in nozzle check "
            "from the printer's control panel if prints are streaked. "
            "Reset the spooler with 'net stop spooler && net start spooler' "
            "on Windows if jobs queue but never print."
        ),
    },
    "account-setup": {
        "title": "Account & Access Setup",
        "text": (
            "New employees receive SSO access after HR completes the "
            "onboarding form. If you see 'Access Denied' at the SSO "
            "portal, confirm your email domain is correct and that "
            "your manager has approved the request in the IAM dashboard. "
            "For MFA setup, scan the QR code with an authenticator app "
            "and enter the 6-digit code. If the code is rejected, "
            "check that your phone's clock is synced to NTP — "
            "drift over 30 seconds will cause failures. "
            "To reset a forgotten password, use the 'Forgot password' "
            "link which sends a 15-minute token to your registered email."
        ),
    },
}   


