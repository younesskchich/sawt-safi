import type { Lang, T } from '../i18n';
import { WaveIcon } from './Icons';

interface Props {
  t: T;
  lang: Lang;
  onLang: (l: Lang) => void;
}

export default function Header({ t, lang, onLang }: Props) {
  return (
    <header className="header">
      <div className="wrap header-inner">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">
            <WaveIcon size={20} />
          </span>
          <span className="brand-text">
            <span className="brand-name">{t('appName')}</span>
            <span className="brand-sub">{t('appSub')}</span>
          </span>
        </div>

        <div className="lang-toggle" role="group" aria-label="Language / اللغة">
          <button type="button" aria-pressed={lang === 'ar'} onClick={() => onLang('ar')} lang="ar">
            العربية
          </button>
          <button type="button" aria-pressed={lang === 'en'} onClick={() => onLang('en')} lang="en">
            English
          </button>
        </div>
      </div>
    </header>
  );
}
