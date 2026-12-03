import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const indexJsPath = path.resolve(__dirname, "..", "static", "js", "index.js");
const indexJsSource = fs.readFileSync(indexJsPath, "utf-8");

function createFrontendHarness() {
  const ajaxCalls = [];

  const remoteElement = {
    offsetHeight: 800,
    offsetWidth: 400,
    offsetLeft: 10,
    offsetTop: 20,
    onmousedown: null,
    onmousemove: null,
    onmouseup: null,
    attributes: { src: "http://127.0.0.1:8200" },
    styles: { width: "50%", height: "50%" },
  };

  const elements = {
    "#remote": {
      raw: remoteElement,
      attr(name, value) {
        if (value === undefined) return remoteElement.attributes[name];
        remoteElement.attributes[name] = value;
        return this;
      },
      css(styles) {
        Object.assign(remoteElement.styles, styles);
        return this;
      },
    },
    "#connect-input": {
      value: "8200",
      val(next) {
        if (next === undefined) return this.value;
        this.value = next;
        return this;
      },
    },
    "#main-send": {
      value: "",
      handlers: {},
      val(next) {
        if (next === undefined) return this.value;
        this.value = next;
        return this;
      },
      focus(fn) {
        this.handlers.focus = fn;
        return this;
      },
      keydown(fn) {
        this.handlers.keydown = fn;
        return this;
      },
    },
    "#size-range": {
      value: "50",
      handlers: {},
      val(next) {
        if (next === undefined) return this.value;
        this.value = next;
        return this;
      },
      on(eventNames, fn) {
        this.handlers[eventNames] = fn;
        return this;
      },
    },
    "#size-value": {
      content: "Source Size: 50%",
      html(next) {
        if (next === undefined) return this.content;
        this.content = next;
        return this;
      },
    },
  };

  for (const selector of [
    "#connect-stream",
    ".home",
    ".lock",
    ".screenshot",
    ".reboot",
    ".rotation",
  ]) {
    elements[selector] = {
      handlers: {},
      click(fn) {
        this.handlers.click = fn;
        return this;
      },
    };
  }

  function $(selector) {
    if (!elements[selector]) {
      throw new Error(`Unexpected jQuery selector: ${selector}`);
    }
    return elements[selector];
  }

  $.ajax = (opts) => {
    ajaxCalls.push(opts);
  };

  const sandbox = {
    window: {},
    document: {
      getElementById(id) {
        return elements[`#${id}`]?.raw ?? null;
      },
    },
    $,
    console: { log() {} },
  };

  vm.runInNewContext(indexJsSource, sandbox);
  sandbox.window.onload();

  return { ajaxCalls, elements, remoteElement };
}

test("clicking remote screen without dragging posts normalized /click coordinates", () => {
  const { ajaxCalls, remoteElement } = createFrontendHarness();

  const prevent = remoteElement.onmousedown({ offsetX: 210, offsetY: 420 });
  assert.equal(prevent, false);
  remoteElement.onmouseup();

  assert.equal(ajaxCalls.length, 1);
  assert.equal(ajaxCalls[0].url, "http://localhost:5000/click");
  assert.equal(ajaxCalls[0].type, "POST");
  assert.deepEqual(JSON.parse(ajaxCalls[0].data.data), {
    disX: "0.50",
    disY: "0.50",
  });
});

test("dragging on remote screen posts normalized /drag start and end coordinates", () => {
  const { ajaxCalls, remoteElement } = createFrontendHarness();

  remoteElement.onmousedown({ offsetX: 50, offsetY: 620 });
  remoteElement.onmousemove({ offsetX: 50, offsetY: 220 });
  remoteElement.onmouseup();

  assert.equal(ajaxCalls.length, 1);
  assert.equal(ajaxCalls[0].url, "http://localhost:5000/drag");
  assert.equal(ajaxCalls[0].type, "POST");
  assert.deepEqual(JSON.parse(ajaxCalls[0].data.data), {
    disX: "0.10",
    disY: "0.75",
    toX: "0.10",
    toY: "0.25",
  });
  assert.equal(remoteElement.onmousemove, null);
});

test("keyboard shortcuts in #main-send trigger /send, /backspace, and /enter", () => {
  const { ajaxCalls, elements } = createFrontendHarness();
  const mainSend = elements["#main-send"];

  mainSend.handlers.focus();

  mainSend.value = "hello ios";
  mainSend.handlers.keydown({ keyCode: 13, ctrlKey: 1, shiftKey: 0 });
  assert.equal(ajaxCalls[0].url, "http://localhost:5000/send");
  assert.deepEqual(JSON.parse(ajaxCalls[0].data.data), { text: "hello ios" });
  assert.equal(mainSend.value, "");

  mainSend.handlers.keydown({ keyCode: 8, ctrlKey: 1, shiftKey: 0 });
  assert.equal(ajaxCalls[1].url, "http://localhost:5000/backspace");
  assert.equal(ajaxCalls[1].type, "POST");

  mainSend.value = "unsent";
  mainSend.handlers.keydown({ keyCode: 13, ctrlKey: 0, shiftKey: 1 });
  assert.equal(ajaxCalls[2].url, "http://localhost:5000/enter");
  assert.equal(ajaxCalls[2].type, "POST");
  assert.equal(mainSend.value, "");
});

test("connect button relays port via /remote and updates #remote stream src", () => {
  const { ajaxCalls, elements, remoteElement } = createFrontendHarness();
  elements["#connect-input"].value = "9123";

  elements["#connect-stream"].handlers.click();

  assert.equal(ajaxCalls.length, 1);
  assert.equal(ajaxCalls[0].url, "http://localhost:5000/remote");
  assert.deepEqual(JSON.parse(ajaxCalls[0].data.data), { text: "9123" });
  assert.equal(remoteElement.attributes.src, "http://127.0.0.1:9123");
});

test("control buttons trigger expected POST endpoints", () => {
  const { ajaxCalls, elements } = createFrontendHarness();
  const expected = [
    [".home", "http://localhost:5000/home"],
    [".lock", "http://localhost:5000/lock"],
    [".screenshot", "http://localhost:5000/screenshot"],
    [".reboot", "http://localhost:5000/reboot"],
    [".rotation", "http://localhost:5000/rotation"],
  ];

  for (const [selector, url] of expected) {
    elements[selector].handlers.click();
  }

  assert.deepEqual(
    ajaxCalls.map((c) => [c.url, c.type]),
    expected.map(([, url]) => [url, "POST"]),
  );
});

test("resize slider updates #remote dimensions and #size-value label", () => {
  const { elements, remoteElement } = createFrontendHarness();
  const slider = elements["#size-range"];
  slider.value = "75";

  slider.handlers["input propertychange"]();

  assert.deepEqual(remoteElement.styles, { width: "75%", height: "75%" });
  assert.equal(elements["#size-value"].content, "Source Size: 75%");
});
