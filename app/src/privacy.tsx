// The privacy policy, inside the app. The same words as on the website: make-words.mjs takes them from site/texts.
import { useEffect, useState } from 'preact/hooks';
import { PRIVACY } from './native';
import { back, Button, Icon, Skeleton } from './ui';
import { language, t } from './words';

const files = import.meta.glob<{ default: [string, string][] }>('./words/privacy-*.json');
export function PrivacyScreen() {
  const [parts, setParts] = useState<[string, string][] | null>(null);
  useEffect(() => { void files[`./words/privacy-${language}.json`]().then(file => setParts(file.default)); }, []);
  return <section class="screen privacy">
    <header class="bar"><Button icon="back" label={t('Back')} onClick={back} /><div class="title"><span><b>{t('Privacy policy')}</b></span></div></header>
    <div class="scroll">{!parts && <Skeleton kind="lines" />}
      {parts?.map(([title, text]) => <div key={title} class="card"><h3>{title}</h3><p dangerouslySetInnerHTML={{ __html: text }} /></div>)}
      <div class="card"><a class="option" href={PRIVACY} target="_blank" rel="noopener noreferrer"><Icon name="globe" /><span>{t('Open on the website')}</span><Icon name="right" size={16} /></a></div></div>
  </section>;
}
