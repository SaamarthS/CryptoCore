"""Optional end-to-end test. Start the local lab and run from the repository root."""
import os
from pathlib import Path

from playwright.sync_api import sync_playwright, expect
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

image = Path("docs/logisim-panel.png")
raw = image.read_bytes()
key = bytes(range(16))
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel=os.getenv("EDGE_CHANNEL", "msedge"))
    page = browser.new_page(viewport={"width": 1366, "height": 900})
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(12000)
    page.goto("http://127.0.0.1:8510/#image")

    def el(name):
        return page.locator("#" + name)

    expect(el("fileName")).to_have_text("dusk.png")
    el("encryptBlock").click()
    expect(el("saveBlock")).to_be_enabled(timeout=45000)
    expect(el("position")).to_have_text("Clock 11 / 11")
    el("upload").set_input_files(image)
    expect(el("fileName")).to_have_text(image.name)
    expect(el("display")).to_be_hidden()
    el("nextPage").click()
    page.get_by_role("button", name="Select block 10", exact=True).click()
    for n in [10, (len(raw)-1)//16]:
        if n != 10:
            el("jump").fill(str(n))
            el("jump").press("Enter")
        data = raw[16*n:16*n+16].ljust(16, b"\x00")
        expect(el("plain")).to_have_text(data.hex().upper())
        with page.expect_request("**/trace/aes128") as req:
            el("encryptBlock").click()
        assert req.value.post_data_json == dict(data=data.hex().upper(), key=key.hex().upper())
        expect(el("blockResult")).to_be_visible(timeout=45000)
        el("play").click()
        el("rewind").click()
        for i in range(11):
            el("next").click()
            expect(el("position")).to_have_text(f"Clock {i+1} / 11")
            if i == 1:
                page.locator('[data-lane="5"]').click()
                expect(el("inspect")).to_contain_text("LANE 5")
        cipher = Cipher(algorithms.AES(key), modes.ECB()).encryptor().update(data)
        expect(el("resultBytes")).to_have_text(cipher.hex(" ").upper())
        with page.expect_download() as download:
            el("saveBlock").click()
        assert Path(download.value.path()).read_bytes() == cipher
        print("Verified block", n, len(raw[16*n:16*n+16]), cipher.hex())
    el("imageKey").fill("00")
    expect(el("display")).to_be_hidden()
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("button", name="Processor", exact=True).click()
    expect(el("display")).to_be_visible(timeout=45000)
    expect(el("source")).to_contain_text("serial_lab")
    assert not errors, errors
    browser.close()
