"""The App Store texts in every language. Writes store.config.json, which `eas metadata:push` sends to App Store Connect.

Apple does not allow other companies' names in the app's name, subtitle or keywords, so WhatsApp appears only in the description, to say what the app works with.
"""
import json
import re
from pathlib import Path

from more import full

SITE = "https://myattic.navygeeks.in"
STORES = {"en": ["en-US"], "es": ["es-ES", "es-MX"], "pt": ["pt-BR"], "de": ["de-DE"], "it": ["it"], "fr": ["fr-FR"], "tr": ["tr"], "hi": ["hi"]}

# name (30) | subtitle (30) | keywords (100) | promotional text (170)
# Chosen from what the App Store itself suggests while people type (December 2026): "chat backup" leads in the US, India and Germany, then "chat history" and
# "backup messages"; "respaldo" in Mexico, "backup" in Brazil and Italy, "sauvegarde" in France, "yedekleme" in Turkey. "Recover deleted messages" is
# searched a lot too, but My Attic cannot do that, so it is not used. The name was chosen by the owner and is
# the same in every language. If App Review objects to "WA" or "Google Drive" in it, go back to "Attic: Chat Backup Viewer".
SHORT = {
    "en": ("Attic: WA Backup Google Drive", "Find old messages & history", "chat,viewer,reader,read,archive,photos,videos,storage,search,group,voice,media,documents,phone", "Your chat backup, easy to read. Find any old message in a second, with photos, videos and voice messages."),
    "es": ("Attic: WA Backup Google Drive", "Historial y mensajes antiguos", "copia,seguridad,chats,respaldo,leer,buscar,fotos,videos,guardar,grupos,audios,documentos,espacio", "Tu copia de chats, fácil de leer. Encuentra cualquier mensaje antiguo en un segundo, con fotos, vídeos y audios."),
    "mx": ("Attic: WA Backup Google Drive", "Historial y mensajes antiguos", "respaldo,chats,copia,seguridad,leer,buscar,fotos,videos,guardar,grupos,audios,documentos,espacio", "Tu respaldo de chats, fácil de leer. Encuentra cualquier mensaje antiguo en un segundo, con fotos, videos y audios."),
    "pt": ("Attic: WA Backup Google Drive", "Leia e ache mensagens antigas", "conversas,chat,historico,fotos,videos,salvar,buscar,grupos,audios,documentos,espaco,seguranca", "Seu backup de conversas, fácil de ler. Ache qualquer mensagem antiga em um segundo, com fotos, vídeos e áudios."),
    "de": ("Attic: WA Backup Google Drive", "Verlauf & alte Nachrichten", "chat,lesen,finden,sichern,archiv,fotos,videos,speicher,suchen,gruppen,dokumente,handy", "Dein Chat-Backup, leicht zu lesen. Finde jede alte Nachricht in einer Sekunde, mit Fotos, Videos und Sprachnachrichten."),
    "it": ("Attic: WA Backup Google Drive", "Cronologia e vecchi messaggi", "chat,salvare,leggere,foto,video,spazio,cercare,trova,gruppi,vocali,documenti,archivio,copia", "Il tuo backup delle chat, facile da leggere. Trova ogni vecchio messaggio in un secondo, con foto, video e vocali."),
    "fr": ("Attic: WA Backup Google Drive", "Retrouvez vos vieux messages", "sauvegarde,discussion,historique,photo,video,lire,chercher,garder,groupes,vocaux,documents,stockage", "Votre sauvegarde de discussions, facile à lire. Retrouvez chaque ancien message en une seconde, avec photos, vidéos et vocaux."),
    "tr": ("Attic: WA Backup Google Drive", "Eski mesajları bul ve oku", "yedekleme,sohbet,chat,gecmis,fotograf,video,kaydet,arama,saklama,grup,sesli,belge,depolama,arsiv", "Sohbet yedeğiniz, okuması kolay. Eski bir mesajı bir saniyede bulun; fotoğraf, video ve sesli mesajlarla."),
    "hi": ("Attic: WA Backup Google Drive", "पुराने मैसेज ढूंढें और पढ़ें", "chat,चैट,बैकअप,history,message,viewer,photo,video,phone,storage,फ़ोटो,वीडियो,हिस्ट्री,ग्रुप,सर्च", "आपका चैट बैकअप, पढ़ने में आसान। कोई भी पुराना मैसेज एक सेकंड में ढूंढें, फ़ोटो, वीडियो और वॉइस मैसेज के साथ।"),
}
LONG = {
"en": """WhatsApp backup using Google Drive™, finally easy to read. Your whole chat history, with search.

My Attic opens the WhatsApp backup you saved in your own Google Drive. Read your WhatsApp chats just like in a messenger, search every message as you type, and open photos, videos, voice notes and documents. You can read and search your messages without internet. Photos and videos need internet the first time you open them.

HOW IT WORKS
1. On a Mac, the free My Attic app saves your WhatsApp chats from an iPhone backup to your own Google Drive. You find it at myattic.navygeeks.in.
2. On your iPhone, open My Attic and sign in with the same Google account.
3. Read, search, done.

No backup yet? Tap "Look around with sample chats" and try it first.

WHAT YOU CAN DO
• Search years of messages in a second
• Keep what you delete: messages and photos you delete in WhatsApp after a backup stay here
• See all photos and videos by month
• See which chats take the most space
• Open PDF, Word, PowerPoint, Excel, ZIP and more
• Share a file, or copy its Google Drive link
• Lock the app with Face ID
• Pick a look: three themes, light or dark, three icons

ONLY YOURS
No ads. No tracking. No account with us. Your chats go straight from your Google Drive to your iPhone. My Attic can only see the files it made. Sign out, and everything is gone from the phone.

Free. No subscription, nothing locked, open source.

My Attic is an independent app. It is not made by or connected with WhatsApp, Meta or Google. Google Drive is a trademark of Google LLC.""",
"es": """Tu copia de WhatsApp en Google Drive™, por fin fácil de leer. Todo tu historial, con buscador.

My Attic abre la copia de WhatsApp que guardaste en tu propio Google Drive. Lee tus chats de WhatsApp como en una app de mensajes, busca mientras escribes y abre fotos, vídeos, notas de voz y documentos. Puedes leer y buscar tus mensajes sin internet. Las fotos y los vídeos necesitan internet la primera vez que los abres.

CÓMO FUNCIONA
1. En un Mac, la app gratis My Attic guarda tus chats de WhatsApp desde una copia del iPhone en tu propio Google Drive. La encuentras en myattic.navygeeks.in.
2. En tu iPhone, abre My Attic e inicia sesión con la misma cuenta de Google.
3. Lee, busca y listo.

¿Aún no tienes copia? Toca «Probar con chats de ejemplo» y pruébala.

QUÉ PUEDES HACER
• Buscar en años de mensajes en un segundo
• Conservar lo que borras: lo que elimines en WhatsApp después de una copia sigue aquí
• Ver todas las fotos y vídeos por mes
• Ver qué chats ocupan más
• Abrir PDF, Word, PowerPoint, Excel, ZIP y más
• Compartir un archivo o copiar su enlace de Google Drive
• Bloquear la app con Face ID
• Elegir el aspecto: tres temas, claro u oscuro, tres iconos

SOLO TUYO
Sin anuncios. Sin rastreo. Sin cuenta con nosotros. Tus chats van directamente de tu Google Drive a tu iPhone. My Attic solo puede ver los archivos que ha creado. Cierra sesión y todo desaparece del teléfono.

Gratis. Sin suscripción, sin nada bloqueado, de código abierto.

My Attic es una app independiente. No está hecha por WhatsApp, Meta ni Google, ni tiene relación con ellos. Google Drive es una marca de Google LLC.""",
"pt": """Seu backup do WhatsApp no Google Drive™, enfim fácil de ler. Todo o histórico, com busca.

O My Attic abre o backup do WhatsApp que você salvou no seu próprio Google Drive. Leia suas conversas do WhatsApp como em um app de mensagens, busque enquanto digita e abra fotos, vídeos, áudios e documentos. Você lê e busca suas mensagens sem internet. Fotos e vídeos precisam de internet na primeira vez que você os abre.

COMO FUNCIONA
1. No Mac, o app grátis My Attic salva suas conversas do WhatsApp, de um backup do iPhone, no seu próprio Google Drive. Ele está em myattic.navygeeks.in.
2. No iPhone, abra o My Attic e entre com a mesma conta do Google.
3. Leia, busque e pronto.

Ainda não tem backup? Toque em “Ver com conversas de exemplo” e experimente.

O QUE DÁ PARA FAZER
• Buscar em anos de mensagens em um segundo
• Guardar o que você apaga: o que sair do WhatsApp depois de um backup continua aqui
• Ver todas as fotos e vídeos por mês
• Ver quais conversas ocupam mais espaço
• Abrir PDF, Word, PowerPoint, Excel, ZIP e mais
• Compartilhar um arquivo ou copiar o link do Google Drive
• Bloquear o app com Face ID
• Escolher o visual: três temas, claro ou escuro, três ícones

SÓ SEU
Sem anúncios. Sem rastreio. Sem conta com a gente. Suas conversas vão direto do seu Google Drive para o iPhone. O My Attic só vê os arquivos que ele mesmo criou. Saia, e tudo some do celular.

Grátis. Sem assinatura, sem nada bloqueado, código aberto.

O My Attic é um app independente. Não é feito pelo WhatsApp, pela Meta ou pelo Google, nem tem ligação com eles. Google Drive é uma marca da Google LLC.""",
"de": """Dein WhatsApp-Backup in Google Drive™, endlich leicht zu lesen. Dein ganzer Chatverlauf, mit Suche.

My Attic öffnet das WhatsApp-Backup, das du in deinem eigenen Google Drive gesichert hast. Lies deine WhatsApp-Chats wie in einem Messenger, such schon beim Tippen und öffne Fotos, Videos, Sprachnachrichten und Dokumente. Deine Nachrichten kannst du ohne Internet lesen und durchsuchen. Fotos und Videos brauchen beim ersten Öffnen Internet.

SO GEHT’S
1. Am Mac sichert die kostenlose App My Attic deine WhatsApp-Chats aus einem iPhone-Backup in deinem eigenen Google Drive. Du findest sie auf myattic.navygeeks.in.
2. Öffne My Attic auf dem iPhone und melde dich mit demselben Google-Konto an.
3. Lesen, suchen, fertig.

Noch kein Backup? Tippe auf „Mit Beispiel-Chats ausprobieren“.

DAS KANNST DU
• Jahre voller Nachrichten in einer Sekunde durchsuchen
• Behalten, was du löschst: Was du nach einem Backup in WhatsApp löschst, bleibt hier
• Alle Fotos und Videos nach Monat sehen
• Sehen, welche Chats am meisten Platz brauchen
• PDF, Word, PowerPoint, Excel, ZIP und mehr öffnen
• Dateien teilen oder den Google-Drive-Link kopieren
• Die App mit Face ID sperren
• Dein Design wählen: drei Themen, hell oder dunkel, drei Symbole

NUR DEINS
Keine Werbung. Kein Tracking. Kein Konto bei uns. Deine Chats gehen direkt von deinem Google Drive aufs iPhone. My Attic sieht nur Dateien, die es selbst angelegt hat. Melde dich ab, und alles ist vom Handy weg.

Kostenlos. Kein Abo, nichts gesperrt, Open Source.

My Attic ist eine unabhängige App. Sie stammt nicht von WhatsApp, Meta oder Google und ist nicht mit ihnen verbunden. Google Drive ist eine Marke von Google LLC.""",
"it": """Il tuo backup di WhatsApp su Google Drive™, finalmente facile da leggere. Tutta la cronologia, con ricerca.

My Attic apre il backup di WhatsApp che hai salvato nel tuo Google Drive. Leggi le tue chat di WhatsApp come in un’app di messaggi, cerca mentre scrivi e apri foto, video, messaggi vocali e documenti. Puoi leggere e cercare i tuoi messaggi senza internet. Foto e video hanno bisogno di internet la prima volta che li apri.

COME FUNZIONA
1. Sul Mac, l’app gratuita My Attic salva le tue chat di WhatsApp da un backup dell’iPhone nel tuo Google Drive. La trovi su myattic.navygeeks.in.
2. Sull’iPhone, apri My Attic e accedi con lo stesso account Google.
3. Leggi, cerca, fatto.

Non hai ancora un backup? Tocca “Prova con chat di esempio”.

COSA PUOI FARE
• Cercare in anni di messaggi in un secondo
• Tenere quello che cancelli: ciò che elimini da WhatsApp dopo un backup resta qui
• Vedere tutte le foto e i video per mese
• Vedere quali chat occupano più spazio
• Aprire PDF, Word, PowerPoint, Excel, ZIP e altro
• Condividere un file o copiare il link di Google Drive
• Bloccare l’app con Face ID
• Scegliere lo stile: tre temi, chiaro o scuro, tre icone

SOLO TUO
Niente pubblicità. Niente tracciamento. Nessun account con noi. Le chat vanno direttamente dal tuo Google Drive all’iPhone. My Attic vede solo i file che ha creato. Esci, e tutto sparisce dal telefono.

Gratis. Nessun abbonamento, niente bloccato, open source.

My Attic è un’app indipendente. Non è fatta da WhatsApp, Meta o Google e non è collegata a loro. Google Drive è un marchio di Google LLC.""",
"fr": """Votre sauvegarde WhatsApp dans Google Drive™, enfin facile à lire. Tout votre historique, avec recherche.

My Attic ouvre la sauvegarde WhatsApp gardée dans votre propre Google Drive. Lisez vos discussions WhatsApp comme dans une messagerie, cherchez pendant que vous tapez, ouvrez photos, vidéos, messages vocaux et documents. Vos messages se lisent et se cherchent sans internet. Les photos et vidéos ont besoin d’internet la première fois que vous les ouvrez.

COMMENT ÇA MARCHE
1. Sur un Mac, l’app gratuite My Attic garde vos discussions WhatsApp, depuis une sauvegarde de l’iPhone, dans votre propre Google Drive. Elle est sur myattic.navygeeks.in.
2. Sur l’iPhone, ouvrez My Attic et connectez-vous avec le même compte Google.
3. Lisez, cherchez, c’est tout.

Pas encore de sauvegarde ? Touchez « Essayer avec des discussions d’exemple ».

CE QUE VOUS POUVEZ FAIRE
• Chercher dans des années de messages en une seconde
• Garder ce que vous effacez : ce que vous supprimez dans WhatsApp après une sauvegarde reste ici
• Voir toutes les photos et vidéos par mois
• Voir quelles discussions prennent le plus de place
• Ouvrir PDF, Word, PowerPoint, Excel, ZIP et plus
• Partager un fichier ou copier son lien Google Drive
• Verrouiller l’app avec Face ID
• Choisir le style : trois thèmes, clair ou sombre, trois icônes

RIEN QU’À VOUS
Pas de publicité. Pas de suivi. Pas de compte chez nous. Vos discussions vont directement de votre Google Drive à votre iPhone. My Attic ne voit que les fichiers qu’elle a créés. Déconnectez-vous, et tout disparaît du téléphone.

Gratuit. Pas d’abonnement, rien de bloqué, open source.

My Attic est une app indépendante. Elle n’est pas faite par WhatsApp, Meta ou Google et n’a aucun lien avec eux. Google Drive est une marque de Google LLC.""",
"tr": """Google Drive™’daki WhatsApp yedeğiniz, sonunda okuması kolay. Tüm sohbet geçmişiniz, aramayla.

My Attic, kendi Google Drive’ınıza kaydettiğiniz WhatsApp yedeğini açar. WhatsApp sohbetlerinizi bir mesajlaşma uygulamasındaki gibi okuyun, yazarken arayın; fotoğraf, video, sesli mesaj ve belgeleri açın. Mesajlarınızı internetsiz okuyup arayabilirsiniz. Fotoğraf ve videolar ilk açılışta internet ister.

NASIL ÇALIŞIR
1. Mac’te ücretsiz My Attic uygulaması, WhatsApp sohbetlerinizi iPhone yedeğinden kendi Google Drive’ınıza kaydeder. Adresi: myattic.navygeeks.in.
2. iPhone’da My Attic’i açın ve aynı Google hesabıyla giriş yapın.
3. Okuyun, arayın, bu kadar.

Henüz yedeğiniz yok mu? “Örnek sohbetlerle dene”ye dokunun.

NELER YAPABİLİRSİNİZ
• Yılların mesajlarında bir saniyede arama
• Sildiklerinizi saklama: yedekten sonra WhatsApp’ta sildikleriniz burada kalır
• Tüm fotoğraf ve videoları aylara göre görme
• En çok yer kaplayan sohbetleri görme
• PDF, Word, PowerPoint, Excel, ZIP ve daha fazlasını açma
• Dosya paylaşma veya Google Drive bağlantısını kopyalama
• Uygulamayı Face ID ile kilitleme
• Görünüm seçme: üç tema, açık veya koyu, üç simge

YALNIZCA SİZİN
Reklam yok. İzleme yok. Bizde hesap yok. Sohbetleriniz Google Drive’ınızdan doğrudan iPhone’unuza gelir. My Attic yalnızca kendi oluşturduğu dosyaları görür. Çıkış yapın, telefondan her şey silinir.

Ücretsiz. Abonelik yok, kilitli özellik yok, açık kaynak.

My Attic bağımsız bir uygulamadır. WhatsApp, Meta veya Google tarafından yapılmamıştır ve onlarla bağlantısı yoktur. Google Drive, Google LLC’nin markasıdır.""",
"hi": """Google Drive™ में आपका WhatsApp बैकअप, अब पढ़ने में आसान। पूरी चैट हिस्ट्री, सर्च के साथ।

My Attic आपके Google Drive में सेव WhatsApp बैकअप खोलता है। अपनी WhatsApp चैट मैसेंजर की तरह पढ़ें, टाइप करते ही खोजें और फ़ोटो, वीडियो, वॉइस नोट और डॉक्यूमेंट खोलें। मैसेज बिना इंटरनेट के पढ़ और खोज सकते हैं। फ़ोटो और वीडियो पहली बार खोलने पर इंटरनेट चाहिए।

कैसे काम करता है
1. Mac पर फ़्री My Attic ऐप iPhone के बैकअप से आपकी WhatsApp चैट आपके अपने Google Drive में सेव करता है। यह myattic.navygeeks.in पर मिलेगा।
2. iPhone पर My Attic खोलें और उसी Google अकाउंट से साइन इन करें।
3. पढ़ें, खोजें, बस।

अभी बैकअप नहीं है? “सैंपल चैट देखें” दबाकर ट्राई करें।

आप क्या कर सकते हैं
• सालों के मैसेज एक सेकंड में खोजें
• डिलीट किया हुआ भी रखें: बैकअप के बाद WhatsApp से जो हटाएं, वह यहां रहता है
• सारी फ़ोटो और वीडियो महीने के हिसाब से देखें
• देखें कि कौन सी चैट सबसे ज़्यादा जगह लेती है
• PDF, Word, PowerPoint, Excel, ZIP और बहुत कुछ खोलें
• फ़ाइल शेयर करें या उसका Google Drive लिंक कॉपी करें
• ऐप को Face ID से लॉक करें
• अपना लुक चुनें: तीन थीम, लाइट या डार्क, तीन आइकन

सिर्फ़ आपका
कोई ऐड नहीं। कोई ट्रैकिंग नहीं। हमारे पास कोई अकाउंट नहीं। चैट आपके Google Drive से सीधे आपके iPhone पर आती हैं। My Attic सिर्फ़ अपनी बनाई फ़ाइलें देख सकता है। साइन आउट करें और फ़ोन से सब हट जाएगा।

फ़्री। कोई सब्सक्रिप्शन नहीं, कुछ लॉक नहीं, ओपन सोर्स।

My Attic एक अलग, स्वतंत्र ऐप है। इसे WhatsApp, Meta या Google ने नहीं बनाया और उनसे इसका कोई लेना-देना नहीं है। Google Drive, Google LLC का ट्रेडमार्क है।""",
}
# Pasted into App Review Information by hand, because that form also wants a phone number, which does not belong in a public file.
NOTES = """The attached one-page PDF shows all of this with a diagram.

My Attic is a private reader for a chat backup that the user made and keeps in their own Google Drive.

PURPOSE
People lose old chats and photos when their iPhone is full or replaced. My Attic lets them keep a backup in their own Google Drive, and read and search it on the iPhone. It needs no other app on the iPhone.

HOW TO TEST WITHOUT AN ACCOUNT
1. Open the app, tap your language, and tap "Skip" on the three pictures that explain how it works.
2. Tap "Look around with sample chats". No sign-in is needed. The made-up chats are part of the app and show every feature: chats, search, photos, videos, voice messages, documents, storage, sharing, Face ID lock and themes.
3. To leave them: Settings, "Leave the sample chats".

WHY SAMPLE CHATS INSTEAD OF A DEMO ACCOUNT
A real account holds somebody's private chats, and Google asks for a confirmation on the owner's phone when a new device signs in. The sample chats show every feature. If you prefer an account, please tell us and we will set one up for you.

HOW IT WORKS FOR REAL USERS
1. Our free, open-source Mac app (https://myattic.navygeeks.in) reads the user's own local iPhone backup, the kind Finder makes, and saves the chats and media to the user's own Google Drive.
2. This iPhone app signs in to that Google Drive and downloads the user's own backup. After that, messages can be read and searched without internet. Photos and videos come from Google Drive when they are first opened.
The app does not read other apps' data on the iPhone, does not log in to WhatsApp, does not use any private API, and cannot send messages.

SIGN-IN
There is no My Attic account. "Sign in with Google" is used only to open files in the user's own Google Drive, through the system sign-in sheet (ASWebAuthenticationSession), with the narrow drive.file permission: the app can only see files that My Attic made. Because the app is a client for one specific third-party service that the user already has, no other login applies (guideline 4.8).

DELETING DATA
Settings, "Sign out and delete everything here" ends the app's access to Google Drive (the key is revoked at Google) and deletes all chats and media from the iPhone. We hold no user data, so there is nothing on our side to delete.

PRIVACY
The full privacy policy is inside the app, under Settings. We run no server for this app and collect nothing. Chats go directly from the user's Google Drive to the iPhone.

EXTERNAL SERVICES
Google sign-in and the Google Drive API, with the user's own account. Our website, only to look for small fixes to the app's own screens (see SCREEN FIXES). No analytics, no ads, no payments, no AI.

SCREEN FIXES
The screens are HTML, CSS and JavaScript files inside the app, shown by WebKit. For small corrections the app can download a newer edition of these same files from https://myattic.navygeeks.in/screens/, as section 3.3.1(B) of the Developer Program License Agreement allows. An edition is only accepted with our digital signature. It never changes the purpose of the app, never adds features that were not reviewed, and never contains native code. No such edition exists at the time of this submission.

REGIONS
The app works the same everywhere, in eight languages. It is not in a regulated industry.

NATIVE PARTS
SwiftUI app with the iPhone's own Liquid Glass tab bar, an SQLite database with full-text search on the device, Face ID, Keychain, share sheet, Quick Look and alternate icons. The app is complete without any download of screens.

NAMES
The app name says what the app opens: the user's own WhatsApp ("WA") backup, kept in their own Google Drive. Google Drive is written in full, and the description names its owner. One picture shows the unchanged Drive logo, as Google's brand rules for Drive apps allow. The app is not affiliated with WhatsApp, Meta or Google, and says so. The app itself is called My Attic."""


def build() -> dict:
    info = {}
    for code, stores in STORES.items():
        for name, subtitle, keywords, promo in (SHORT[code], *([SHORT["mx"]] if code == "es" else [])):
            assert len(name) <= 30 and len(subtitle) <= 30 and len(keywords) <= 100 and len(promo) <= 170 and len(full(code, LONG[code])) <= 4000, (code, len(name), len(subtitle), len(keywords), len(promo), len(LONG[code]))
            assert not any(word in (name.replace("Google Drive", "") + subtitle + keywords).lower() for word in ("whatsapp", "google", "meta", "telegram")), code
            words = lambda text: {w for w in re.split(r"[\s,:&]+", text.lower()) if w}  # noqa: E731
            assert not words(keywords) & words(name + " " + subtitle), (code, "a word is used twice")
        base = SITE + ("" if code == "en" else f"/{code}")
        for store in stores:
            name, subtitle, keywords, promo = SHORT["mx" if store == "es-MX" else code]
            info[store] = {"title": name, "subtitle": subtitle, "description": full(code, LONG[code]).replace("vídeos", "videos") if store == "es-MX" else full(code, LONG[code]), "keywords": keywords.split(","), "promoText": promo,
                           "marketingUrl": f"{base}/", "supportUrl": f"{base}/support/", "privacyPolicyUrl": f"{base}/privacy/"}
    return {"configVersion": 0, "apple": {
        "copyright": "2026 Navyansh Kothari", "version": "1.0", "categories": ["UTILITIES", "PRODUCTIVITY"], "info": info,
        "release": {"automaticRelease": True, "phasedRelease": False}}}


if __name__ == "__main__":
    out = Path(__file__).resolve().parents[1] / "store.config.json"
    out.write_text(json.dumps(build(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Wrote", out.name, "for", ", ".join(store for stores in STORES.values() for store in stores), "· review notes", len(NOTES), "of 4000 characters")
