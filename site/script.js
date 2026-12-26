"use strict";

const examples = {
  edit: {
    entry: "video-production",
    brief: "用我提供的本地视频拆镜，生成可离线打开的镜头工作台。在首镜试排一句「慢点，我拉着你。」，放在画面下方，避开人物。保留原片，另存试剪版并对照复查。",
  },
  image: {
    entry: "image-design",
    brief: "为一款东方木质香水设计 3:4 产品海报。以晨光、木纹和通透玻璃表现安静的气质，留出品牌文字空间。先交付视觉方案和最终提示词，不实际生图。",
  },
  video: {
    entry: "aigc-video",
    brief: "为一叶小舟穿过石门、镜头横移揭示云中塔楼，设计一段 8 秒视频方案。重点保证小舟轨迹、空间关系与镜头运动连贯，说明声音策略。先交付导演提示词和必要的素材设计，不实际生成视频。",
  },
  music: {
    entry: "music",
    brief: "设计一首关于雨夜归途的原创中文歌曲。以温暖的木吉他、克制的鼓点和近距离人声，表现从疲惫到释然的情绪。交付歌词结构、风格提示词与编曲方向，不模仿现有歌曲的旋律，不实际生成音频。",
  },
};

const promptField = document.querySelector("#example-prompt");
const entryLink = document.querySelector("#example-entry");
const status = document.querySelector("#copy-status");
let noticeTimer;

function notify(message) {
  clearTimeout(noticeTimer);
  status.textContent = message;
  status.classList.add("visible");
  noticeTimer = setTimeout(() => status.classList.remove("visible"), 4500);
}

document.querySelector(".example-choices").hidden = false;
document.querySelectorAll("[data-example]").forEach((button) => {
  button.addEventListener("click", () => {
    const example = examples[button.dataset.example];
    promptField.value = `请完整读取 skills/${example.entry}/SKILL.md，并只加载当前任务需要的 references。\n\n${example.brief}`;
    promptField.scrollTop = 0;
    entryLink.href = `https://github.com/chenzhiyong1994/AIGC/blob/main/skills/${example.entry}/SKILL.md`;
    document.querySelectorAll("[data-example]").forEach((choice) => {
      choice.setAttribute("aria-pressed", String(choice === button));
    });
  });
});

const frame = document.querySelector("#sample-frame");
const caption = document.querySelector("#sample-caption");
const captionText = document.querySelector("#sample-text");
const captionSize = document.querySelector("#sample-size");
const position = document.querySelector("#sample-position");
const order = document.querySelector("#sample-order");
const warning = document.querySelector("#sample-warning");
const originalButton = document.querySelector("#show-original");
const editButton = document.querySelector("#show-edit");
const copyOrder = document.querySelector('[data-copy="sample-order"]');
let center = { x: 50, y: 87 };
let drag;
let moved = false;

function placeCaption(x, y) {
  // Keep the whole text inside a 4% margin, including its selection outline.
  const frameRect = frame.getBoundingClientRect();
  const textRect = caption.getBoundingClientRect();
  function fit(value, margin) {
    return Math.max(margin, Math.min(100 - margin, Math.round(value)));
  }
  center = {
    x: fit(x, Math.ceil(4 + 50 * textRect.width / frameRect.width)),
    y: fit(y, Math.ceil(4 + 50 * textRect.height / frameRect.height)),
  };
  caption.style.left = center.x + "%";
  caption.style.top = center.y + "%";
  position.textContent = `X ${center.x}% · Y ${center.y}%`;
  order.value = `请用 video-production 的本地镜头编辑器试改我指定的镜头，原工程和素材保持不变。
字幕内容 ${JSON.stringify(caption.textContent)}
字幕中心距画面左边 ${center.x}%，距顶部 ${center.y}%，字号为画面高度的 ${captionSize.value}%。四边留出 4%，检查字幕有没有挡住主体。
另存工程与成片，复看相邻镜头，给我原版和试改版的对照。`;
}

function displayCaption(edited) {
  originalButton.setAttribute("aria-pressed", String(!edited));
  editButton.setAttribute("aria-pressed", String(edited));
  caption.hidden = false;
  caption.style.fontSize = frame.getBoundingClientRect().height * captionSize.value / 100 + "px";
  document.querySelector("#sample-size-label").textContent = captionSize.value + "%";
  caption.textContent = captionText.value.trim();
  const tooWide = caption.getBoundingClientRect().width > frame.getBoundingClientRect().width * .92;
  const invalid = !caption.textContent || tooWide;
  captionText.setAttribute("aria-invalid", String(invalid));
  copyOrder.disabled = invalid;
  warning.hidden = !invalid;
  if (invalid) {
    warning.textContent = tooWide ? "这行字放不下了，试试缩小字号或删几个字。" : "请先写一句字幕。";
    position.textContent = "";
    order.value = "";
  } else {
    placeCaption(center.x, center.y);
  }
  caption.hidden = invalid || !edited;
  document.querySelector("#move-help").textContent = edited
    ? "点击改字，拖动或用方向键移动" : "原图对照 · 修改时自动回到试排";
}

function moveCaption(event) {
  if (drag?.id !== event.pointerId) return;
  if (!moved && Math.hypot(event.clientX - drag.left, event.clientY - drag.top) < 3) return;
  moved = true;
  const bounds = frame.getBoundingClientRect();
  placeCaption(drag.x + 100 * (event.clientX - drag.left) / bounds.width,
    drag.y + 100 * (event.clientY - drag.top) / bounds.height);
}

caption.addEventListener("pointerdown", (event) => {
  if (!event.isPrimary || event.button !== 0) return;
  moved = false;
  drag = { ...center, id: event.pointerId, left: event.clientX, top: event.clientY };
  caption.setPointerCapture(event.pointerId);
});
caption.addEventListener("pointermove", moveCaption);
caption.addEventListener("pointerup", moveCaption);
caption.addEventListener("lostpointercapture", () => { drag = undefined; });
caption.addEventListener("click", (event) => {
  if (event.detail === 0 || !moved) {
    captionText.focus();
    captionText.select();
  }
});
caption.addEventListener("keydown", (event) => {
  const delta = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key];
  if (!delta) return;
  event.preventDefault();
  placeCaption(center.x + delta[0], center.y + delta[1]);
});

document.querySelector("#sample-switch").hidden = false;
document.querySelector("#sample-tools").hidden = false;
document.querySelector("#try-sample").hidden = false;
document.querySelector("#try-sample").addEventListener("click", () => {
  displayCaption(true);
  captionText.focus({preventScroll: true});
  captionText.select();
});
document.querySelector("#sample-reset").addEventListener("click", () => {
  captionText.value = captionText.defaultValue;
  captionSize.value = captionSize.defaultValue;
  center = { x: 50, y: 87 };
  displayCaption(true);
});
originalButton.addEventListener("click", () => displayCaption(false));
editButton.addEventListener("click", () => displayCaption(true));
for (const field of [captionText, captionSize]) {
  field.addEventListener("input", () => displayCaption(true));
}
displayCaption(true);
window.addEventListener("resize", () => displayCaption(editButton.getAttribute("aria-pressed") === "true"));

document.querySelectorAll("[data-copy]").forEach((button) => {
  button.hidden = false;
  button.addEventListener("click", async () => {
    const source = document.getElementById(button.dataset.copy);
    const text = source instanceof HTMLTextAreaElement ? source.value : source.textContent;
    try {
      if (!navigator.clipboard?.writeText) throw new Error("Clipboard unavailable");
      await navigator.clipboard.writeText(text);
      notify(source === order ? "已复制试排要求，可以交给本地 Agent。" :
        source === promptField ? "已复制任务示例，可以交给 Agent 开始创作。" : "已复制克隆命令。");
    } catch {
      if (source instanceof HTMLTextAreaElement) {
        if (source === order) document.querySelector("#sample-details").open = true;
        source.focus();
        source.select();
      } else {
        const selection = window.getSelection();
        const range = document.createRange();
        range.selectNodeContents(source);
        selection.removeAllRanges();
        selection.addRange(range);
      }
      notify("浏览器未允许自动复制，已选中文字，请手动复制。");
    }
  });
});
