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
      keydownListeners: [],
      val(next) {
        if (next === undefined) return this.value;
        this.value = next;
        return this;
      },
      focus() {
        return this;
      },
      keydown(fn) {
        this.keydownListeners.push(fn);
        return this;
      },
      triggerKeydown(evt) {
        for (const fn of this.keydownListeners) {
          fn(evt);
        }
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

test("clicking remote screen without dragging posts normalized /click and clears handlers", () => {
  const { ajaxCalls, remoteElement } = createFrontendHarness();

  const prevent = remoteElement.onmousedown({ offsetX: 210, offsetY: 420 });
  assert.equal(prevent, false);
  remoteElement.onmouseup();

  assert.equal(ajaxCalls.length, 1);
  assert.equal(ajaxCalls[0].url, "/click");
  assert.equal(ajaxCalls[0].type, "POST");
  assert.equal(ajaxCalls[0].dataType, undefined);
  assert.deepEqual(JSON.parse(ajaxCalls[0].data.data), {
    disX: "0.50",
    disY: "0.50",
  });
  assert.equal(remoteElement.onmousemove, null);
  assert.equal(remoteElement.onmouseup, null);
});

test("dragging on remote screen posts normalized /drag start and end coordinates", () => {
  const { ajaxCalls, remoteElement } = createFrontendHarness();

  remoteElement.onmousedown({ offsetX: 50, offsetY: 620 });
  const initialMouseUp = remoteElement.onmouseup;
  remoteElement.onmousemove({ offsetX: 50, offsetY: 220 });
  assert.equal(remoteElement.onmouseup, initialMouseUp);
  remoteElement.onmouseup();

  assert.equal(ajaxCalls.length, 1);
  assert.equal(ajaxCalls[0].url, "/drag");
  assert.equal(ajaxCalls[0].type, "POST");
  assert.equal(ajaxCalls[0].dataType, undefined);
  assert.deepEqual(JSON.parse(ajaxCalls[0].data.data), {
    disX: "0.10",
    disY: "0.75",
    toX: "0.10",
    toY: "0.25",
  });
  assert.equal(remoteElement.onmousemove, null);
  assert.equal(remoteElement.onmouseup, null);
});

test("keyboard shortcuts in #main-send register once and trigger /send, /backspace, /enter", () => {
  const { ajaxCalls, elements } = createFrontendHarness();
  const mainSend = elements["#main-send"];

  assert.equal(mainSend.keydownListeners.length, 1);

  mainSend.value = "hello ios";
  mainSend.triggerKeydown({ keyCode: 13, ctrlKey: true, shiftKey: false });
  assert.equal(ajaxCalls.length, 1);
  assert.equal(ajaxCalls[0].url, "/send");
  assert.deepEqual(JSON.parse(ajaxCalls[0].data.data), { text: "hello ios" });
  assert.equal(mainSend.value, "");

  mainSend.triggerKeydown({ keyCode: 8, ctrlKey: true, shiftKey: false });
  assert.equal(ajaxCalls.length, 2);
  assert.equal(ajaxCalls[1].url, "/backspace");
  assert.equal(ajaxCalls[1].type, "POST");

  mainSend.value = "unsent";
  mainSend.triggerKeydown({ keyCode: 13, ctrlKey: false, shiftKey: true });
  assert.equal(ajaxCalls.length, 3);
  assert.equal(ajaxCalls[2].url, "/enter");
  assert.equal(ajaxCalls[2].type, "POST");
  assert.equal(mainSend.value, "");
});

test("connect button relays port via /remote and updates #remote stream src", () => {
  const { ajaxCalls, elements, remoteElement } = createFrontendHarness();
  elements["#connect-input"].value = "9123";

  elements["#connect-stream"].handlers.click();

  assert.equal(ajaxCalls.length, 1);
  assert.equal(ajaxCalls[0].url, "/remote");
  assert.deepEqual(JSON.parse(ajaxCalls[0].data.data), { text: "9123" });
  assert.equal(remoteElement.attributes.src, "http://127.0.0.1:9123");
});

test("control buttons trigger expected POST endpoints", () => {
  const { ajaxCalls, elements } = createFrontendHarness();
  const expected = [
    [".home", "/home"],
    [".lock", "/lock"],
    [".screenshot", "/screenshot"],
    [".reboot", "/reboot"],
    [".rotation", "/rotation"],
  ];

  for (const [selector] of expected) {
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
