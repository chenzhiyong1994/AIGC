"use strict";

const examples = {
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

document.querySelectorAll("[data-copy]").forEach((button) => {
  button.hidden = false;
  button.addEventListener("click", async () => {
    const source = document.getElementById(button.dataset.copy);
    const text = source instanceof HTMLTextAreaElement ? source.value : source.textContent;
    try {
      if (!navigator.clipboard?.writeText) throw new Error("Clipboard unavailable");
      await navigator.clipboard.writeText(text);
      notify(source === promptField ? "已复制任务示例，可以交给 Agent 开始创作。" : "已复制克隆命令。");
    } catch {
      if (source instanceof HTMLTextAreaElement) {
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
