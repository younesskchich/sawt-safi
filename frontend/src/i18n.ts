export type Lang = 'ar' | 'en';

type Dict = Record<string, { ar: string; en: string }>;

const dict: Dict = {
  appName: { ar: 'صوت صافي', en: 'VoiceOnly' },
  appSub: { ar: 'VoiceOnly', en: 'صوت صافي' },

  badge: { ar: 'خاص بك · بلا تسجيل', en: 'Personal · no sign-up' },
  heroTitleA: { ar: 'حيّد الموسيقى،', en: 'Strip the music,' },
  heroTitleB: { ar: 'خلّي غير الصوت', en: 'keep the voice' },
  heroSub: {
    ar: 'حمّل الريل ولا الستوري لي فيه شعر ولا كلام، وخود نفس الفيديو بصوت نقي بلا موسيقى، جاهز للنشر.',
    en: 'Drop a Reel or Story with poetry or spoken words and get the same video back with only the clean voice, ready to repost.',
  },

  uploadTitle: { ar: 'دخّل الفيديو', en: 'Drop your video' },
  uploadHint: {
    ar: 'دوز الفيديو هنا، ولا اضغط باش تختارو من التيليفون.',
    en: 'Drag it here, or tap to pick it from your phone.',
  },
  fmtVertical: { ar: '9:16 عمودي', en: '9:16 vertical' },
  fmtMax: { ar: 'حتى {n}', en: 'up to {n}' },
  fmtTypes: { ar: 'MP4 · MOV · WebM', en: 'MP4 · MOV · WebM' },
  dropNow: { ar: 'خليه يطيح', en: 'Drop it' },

  selected: { ar: 'الفيديو المختار', en: 'Selected video' },
  change: { ar: 'بدّل', en: 'Change' },
  remove: { ar: 'حيّد', en: 'Remove' },

  enhanceTitle: { ar: 'تحسين وضوح الصوت', en: 'Enhance voice clarity' },
  enhanceTag: { ar: 'مستحسن للشعر', en: 'for poetry' },
  enhanceHint: {
    ar: 'تنقية الترددات المنخفضة وضبط الجهارة باش الكلام يبان نقي ف الستوري.',
    en: 'High-pass cleanup and gentle loudness matching so the words land clean in a Story.',
  },

  start: { ar: 'حيّد الموسيقى', en: 'Remove the music' },
  starting: { ar: 'كنبداو…', en: 'Starting…' },
  cancel: { ar: 'وقف', en: 'Cancel' },
  cancelling: { ar: 'كنوقّفو…', en: 'Stopping…' },

  uploading: { ar: 'كنرفعو الفيديو…', en: 'Uploading the video…' },
  processingTitle: { ar: 'كنعالجو الفيديو', en: 'Working on it' },
  queued: { ar: 'ف الصف، غادي يبدا دغيا', en: 'Queued — starting shortly' },
  elapsed: { ar: 'الوقت', en: 'Elapsed' },
  eta: { ar: 'الباقي', en: 'Left' },
  sizeLabel: { ar: 'الحجم', en: 'Size' },
  separatorLabel: { ar: 'الموديل', en: 'Model' },

  step_extract: { ar: 'كنستخرجو الصوت', en: 'Extracting the audio' },
  step_separate: { ar: 'كنعزلو الصوت ونحيّدو الموسيقى', en: 'Isolating the voice, removing the music' },
  step_polish: { ar: 'كنحسّنو وضوح الصوت', en: 'Polishing the voice' },
  step_remux: { ar: 'كنعاودو نركّبو الفيديو', en: 'Rebuilding the video' },
  step_finalize: { ar: 'كنجهزو التحميل', en: 'Getting it ready' },

  doneTitle: { ar: 'سالا. الصوت وحدو.', en: 'Done. Voice only.' },
  doneSub: {
    ar: 'قارن بيناتهم، ومن بعد حمّل النسخة النقية.',
    en: 'Compare the two, then download the clean one.',
  },
  before: { ar: 'قبل', en: 'Before' },
  after: { ar: 'بعد', en: 'After' },
  originalPill: { ar: 'بالموسيقى', en: 'with music' },
  cleanPill: { ar: 'صوت نقي', en: 'voice only' },
  download: { ar: 'تحميل الفيديو النقي (MP4)', en: 'Download clean video (MP4)' },
  again: { ar: 'فيديو آخر', en: 'Another video' },

  statDuration: { ar: 'المدة', en: 'Duration' },
  statVideo: { ar: 'الفيديو', en: 'Video' },
  statVideoCopy: { ar: 'بلا إعادة ترميز', en: 'copied, no re-encode' },
  statVideoTranscode: { ar: 'تعاود ترميزو', en: 're-encoded' },
  statAudio: { ar: 'الصوت', en: 'Audio' },
  statTotal: { ar: 'وقت المعالجة', en: 'Processed in' },

  errorTitle: { ar: 'ما قدرناش نكملو', en: 'That did not go through' },
  retry: { ar: 'عاود جرب', en: 'Try again' },
  err_no_audio: {
    ar: 'هاد الفيديو ما فيهش صوت. حمّل نسخة فيها الصوت وعاود.',
    en: 'This video has no audio track. Use a version that has sound and try again.',
  },
  err_unsupported_format: {
    ar: 'هاد النوع ما مدعومش. خدّم MP4 ولا MOV ولا WebM.',
    en: 'That file type is not supported. Use MP4, MOV or WebM.',
  },
  err_too_large: {
    ar: 'الفيديو كبير بزاف. الحد هو {n}.',
    en: 'That video is too large. The limit is {n}.',
  },
  err_duration_too_long: {
    ar: 'الفيديو طويل بزاف. الحد هو {n}.',
    en: 'That video is too long. The limit is {n}.',
  },
  err_queue_full: {
    ar: 'كاين وحد آخر كيتعالج دابا. تسنّى شوية وعاود.',
    en: 'Another video is processing right now. Give it a moment and retry.',
  },
  err_separation_failed: {
    ar: 'فشل عزل الصوت. عاود جرب، ولا بدّل الفيديو.',
    en: 'Vocal isolation failed. Try again, or use another video.',
  },
  err_timeout: {
    ar: 'المعالجة طالت بزاف ووقفت. عاود جرب بفيديو أقصر.',
    en: 'Processing took too long and stopped. Try a shorter video.',
  },
  err_cancelled: { ar: 'وقّفتي المعالجة.', en: 'You stopped it.' },
  err_unauthorized: {
    ar: 'الرابط بلا كود، ولا الكود غالط.',
    en: 'This link needs the passphrase.',
  },
  err_network: {
    ar: 'ما وصلناش للسيرفر. تشيك فالاتصال وعاود.',
    en: 'Could not reach the server. Check the connection and retry.',
  },
  err_internal: {
    ar: 'وقع خطأ فالسيرفر. عاود جرب.',
    en: 'Something broke on the server. Try again.',
  },
  err_expired: {
    ar: 'هاد الفيديو تحيّد من السيرفر. عاود رفعو.',
    en: 'This one was cleaned up from the server. Upload it again.',
  },

  gateTitle: { ar: 'الكود', en: 'Passphrase' },
  gateSub: {
    ar: 'هاد الأداة خاصة. دخّل الكود باش تكمّل.',
    en: 'This tool is private. Enter the passphrase to continue.',
  },
  gateGo: { ar: 'دخول', en: 'Enter' },
  gateWrong: { ar: 'الكود ماشي صحيح.', en: 'That passphrase is wrong.' },

  footPrivacy: { ar: 'الملفات كتحيّد من السيرفر أوتوماتيكياً بعد 15 دقيقة.', en: 'Files are deleted from the server automatically after 15 minutes.' },
  footPersonal: { ar: 'نسخة شخصية', en: 'Personal instance' },
};

export function makeT(lang: Lang) {
  return (key: string, vars?: Record<string, string | number>): string => {
    const entry = dict[key];
    let out = entry ? entry[lang] : key;
    if (vars) {
      for (const [k, v] of Object.entries(vars)) {
        out = out.replace(new RegExp(`\\{${k}\\}`, 'g'), String(v));
      }
    }
    return out;
  };
}

export type T = ReturnType<typeof makeT>;
