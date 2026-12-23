# video-eye 👀

**Video ko har 0.1 second me frames me kaato — phir AI khud un frames ko dekh kar bata dega video me kya hua. Bina koi API key, bina koi setup.**

Simple si baat hai: zyada tar AI ko video seedha samajh nahi aata, use frames chahiye hote hain. To humne ek chhota sa tool banaya jo video leke uske frames kaat deta hai — har 0.1 second par ek frame, chahe scene me kuch hil raha ho ya na ho. Is kaam me koi AI beech me nahi aata, pura kaam ffmpeg karta hai. Frames ke saath ek chhoti si file (`ai_context.txt`) bhi banti hai, jo AI ko batati hai ki video ko kitne frames me kata gaya hai, `frame_00001.jpg` = 0.00 second hai, uske baad har frame 0.1 second aage hai, aur aise hi. Isse AI ko video ka poora scene time ke hisaab se samajh aata hai.

Aur haan, ek sachhi baat: koi bhi AI asal me video ko insaan ki tarah lagaataar nahi dekhta — Gemini jaise models bhi andar frames hi sample karte hain. Ye tool wahi kaam aapki taraf se pehle se karke deta hai, bas itna sa farak hai.

## Download karo, run karo, ho gaya

Bas teen cheez chahiye: Python 3.9+, `ffmpeg`, aur bas. Install karne ke tareeke:

```bash
# Sabse aasan: ek hi line, installer sab kar dega
curl -fsSL https://raw.githubusercontent.com/DEVILmihirYT/video-eye/main/install.sh | sh

# Ya seedha pip se GitHub wala package
pip install "git+https://github.com/DEVILmihirYT/video-eye.git"

# Ya folder clone karke
pkg install ffmpeg            # Termux/Android par
pip install -e .              # is folder me

video-eye doctor              # sab check kar lega; key na ho tab bhi chalega
```

Phir bas:

```bash
video-eye pack video.mp4
```

Ho gaya. Koi config file nahi bharni, koi key nahi daalni. Video ke frames `frame_pack/` folder me mil jayenge.

## Coding agent se use karo (sabse aasan tareeka, bina key)

Agar aapke paas koi coding agent hai — AntiGem, OpenCode, Claude Code, Codex, Antigravity, ya DeepSeek wala koi agent — to baat aur bhi simple hai. Aapko tool ko kuch bolna hi nahi padega:

1. Video file share karo (bas file bhejo, kuch likhne ki zaroorat nahi)
2. Agent andar hi andar is tool ko install karega, video ke har 0.1s par frames kaatega
3. Phir agent **khud apni aankhon se** wo frames dekhega aur aapko jawab dega — timestamps ke saath

Koi bahari API call nahi, koi key nahi mangi jayegi.

Isi liye repo me har agent ke liye uski apni instruction files rakhi hain, taaki jis me bhi kholo, agent ko khud pata chal jaye kya karna hai:

| Agent | Repo me iske liye kya rakha hai |
|---|---|
| AntiGem / OpenCode | `AGENTS.md`, `.opencode/skills/video-eye/SKILL.md`, `.agents/skills/video-eye/SKILL.md` |
| Claude Code | `CLAUDE.md`, `.claude/skills/video-eye/SKILL.md` |
| Codex (OpenAI) | `AGENTS.md`, `.agents/skills/video-eye/SKILL.md` |
| Antigravity (Google) | `AGENTS.md`, `.agents/skills/video-eye/SKILL.md`, `.agents/rules/video-eye.md` |
| DeepSeek wala ya koi aur agent jo `AGENTS.md`/skills follow karta hai | `AGENTS.md`, `.agents/skills/video-eye/SKILL.md` |

## Khud frames kaato, AI ko de do

Agar aap khud kisi AI ko frames bhejna chahte ho (ChatGPT, Claude, Gemini, jo marzi), to:

```bash
video-eye clip video.mp4 --interval 0.1
# -> video_clipped/frames/frame_00001.jpg, frame_00002.jpg ...
# -> saath me ai_context.txt (AI ko samjhane wali file) aur clip_manifest.json
```

`ai_context.txt` ko frames ke saath bhej do — AI ko khud samajh aa jayega video ko kitne tukdo me kata gaya hai. Interval badalna ho to `--interval 0.5` ya `--interval 1` kar do.

Sirf awaaz ka text chahiye ho to:

```bash
video-eye transcribe video.mp4
```

Aur agar movement dekh kar tukde karne wala mode chahiye (default nahi hai, optional hai):

```bash
video-eye segment video.mp4 --mode motion --sensitivity ultra --preview
```

Is mode me jaise hi scene me kuch hilega, wahi se naya tukda shuru hoga — haath ki chhoti si harkat par bhi. `--preview` se pehle dekh sakte ho kaat sahi raha hai ya nahi, bina ek paisa kharch kiye.

## Apne model se poochna hai? (optional)

Agar aap chahte ho tool hi frames kisi model ko bhej kar jawab le aaye, to wo bhi ho jata hai:

```bash
video-eye ask video.mp4 "is video me kya hua?"
```

Iske liye bas us provider ki key environment me honi chahiye jiska model use karna hai — tool khud pehchan lega kaunsi key hai aur sahi model laga dega. Chaaho to `--provider` ya `--model` se khud bhi select kar sakte ho. Local Ollama/LM Studio ke liye koi key hi nahi chahiye.

| Provider | Key kahan se aati hai | Default model |
|---|---|---|
| `openai` | `OPENAI_API_KEY` | gpt-4o-mini |
| `anthropic` | `ANTHROPIC_API_KEY` | claude-sonnet-4-5 |
| `gemini` | `GEMINI_API_KEY` / `GOOGLE_API_KEY` | gemini-2.5-flash |
| `openrouter` | `OPENROUTER_API_KEY` | google/gemini-2.5-flash |
| `groq` | `GROQ_API_KEY` | llama-4-scout |
| `xai` | `XAI_API_KEY` | grok-2-vision-1212 |
| `mistral` | `MISTRAL_API_KEY` | pixtral-12b-2409 |
| `qwen` | `DASHSCOPE_API_KEY` | qwen-vl-max |
| `deepseek` | `DEEPSEEK_API_KEY` | deepseek-chat (ye text-only hai, vision model khud select karna) |
| `ollama` | koi key nahi | llava (local; pehle `ollama pull llava`) |
| `lmstudio` | koi key nahi | local-model |

Key `.env` file me bhi rakh sakte ho (`.env.example` dekh lo). Kuch khaas settings env se bhi badalti hain: `VIDEO_EYE_BASE_URL`, `VIDEO_EYE_API_KEY`, `VIDEO_EYE_MODEL`, `VIDEO_EYE_MAX_FRAMES`, `VIDEO_EYE_MAX_SEGMENTS`, `VIDEO_EYE_NATIVE_VIDEO`, `VIDEO_EYE_TRANSCRIBE_MODEL`.

Ek dhyaan dene wali baat: kuch models poora video file bhi le sakte hain — unke liye `--native-video` hai. Baaki sab ko frames hi bhejte hain, wahi default hai.

## Kitne frames banenge? (zaroor padho)

Default interval 0.1s hai, to hisaab seedha hai: **video ki lambai ÷ 0.1 = frames ki sankhya.**

- 10 second ki video → 100 frames
- 1 minute ki video → 600 frames
- 2 minute ki video → **1,200 frames**

Ye density bade/heavy models ke liye theek hai — ya un agents ke liye jo frames khud batch me dekh lete hain. Chhote models par itne frames daalna practical nahi hoga (har frame ke tokens lagte hain), isliye lambi video par interval badha do: 2 minute par `--interval 1` matlab sirf 120 frames, jo normal AI jaisa hai. Ya motion mode use karo, wo sirf harkat wale hisso par frames leta hai.

Frames ko padhne me aasani ke liye tool unko 1-second ke segment me sajata hai (`--chunk-sec` se badal sakte ho), aur har frame ke saath uska exact timestamp laga deta hai.

## Awaaz (Whisper) ka kya hota hai?

Agar model ko bhejna hai to tool awaaz ko bhi text me badal deta hai (Whisper se, aapke hi endpoint par) aur har line ko usi second ke frames ke saath jod deta hai. Offline chahiye to `pip install faster-whisper` karke `--audio-mode local` kar sakte ho. Par ye hissa poora optional hai — `--no-audio` se band ho jata hai. Agent mode me tool sirf frames deta hai, awaaz wala kaam agent khud decide karega.

## Code se use karna hai?

```python
from video_eye import analyze_video

res = analyze_video("video.mp4", "is video me kya hua?", mode="fixed", interval=0.1,
                    out_dir="out", preview=True)
print(res.answer)
```

Sirf tukde karne hain, model ko nahi bulana? `analyze_video(path, call_model=False)` ya seedha `segment_video` use karo.

## Kuch seemayein (saaf-saaf)

- Camera hil raha ho (pan/shake) to motion mode me wohi harkat gin lega — `low` sensitivity thoda madad karti hai.
- "1 inch ki harkat" kitni dikhegi ye video ki framing par hai; wide shot me chhoti harkat kuch pixels ki hi hogi. `--preview` dekh kar har video par tune kar lena best hai.
- Frames bhej kar jawab ki quality poori tarah us model par hai jise bhej rahe ho.
- `--native-video` har provider par nahi chalta; jahan video file accept hoti hai wahi chalega, baaki jagah frames hi jayenge.

## Test

```bash
python3 -m pytest tests -q
```

Andar segmentation ke unit test hain, ek nakli (stub) server par model + awaaz dono ke test hain, aur ek asli chhota video bana kar check hota hai ki `ultra` mode dono harkatein pakad leta hai ya nahi.
