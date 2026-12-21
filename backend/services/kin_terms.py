"""
Kinship words and reply sentences, per language.

Relations are written as kin codes: a chain of steps from "you" outward, one token per step.

    F father   M mother   P parent
    S son      D daughter C child
    H husband  W wife     E spouse
    B brother  Z sister   G sibling     (+ elder, - younger than the person before)
    prefix h:  half sibling (hB, hZ, hG)
    prefix s:  step relative (sF, sM, sP, sS, sD, sC, sB, sZ, sG)

    FB+   father's elder brother        (Hindi: ताऊ)
    MZH   mother's sister's husband     (Hindi: मौसा)
    FFF   father's father's father      (great-grandfather, परदादा)

The tables map a code to the words used for it; the first word is how we display it.
A word that several codes share (Marathi आजोबा = FF or MF) is read back as all of them.
"""

LANGUAGES = {
    'en': 'English', 'hi': 'Hindi', 'hi-Latn': 'Hinglish (Hindi in Latin script)',
    'mr': 'Marathi', 'bn': 'Bengali', 'ta': 'Tamil', 'te': 'Telugu', 'gu': 'Gujarati', 'pa': 'Punjabi',
}

# English: these are only used to read words; English names are generated (see kinship.name_en).
EN = {
    'F': ['father', 'dad', 'daddy', 'papa', 'pa', 'pop', 'pops'],
    'M': ['mother', 'mom', 'mum', 'mommy', 'mummy', 'mama', 'ma', 'mamma'],
    'P': ['parent', 'parents'],
    'S': ['son', 'sons'], 'D': ['daughter', 'daughters'], 'C': ['child', 'children', 'kid', 'kids'],
    'H': ['husband', 'hubby'], 'W': ['wife', 'wifey'], 'E': ['spouse', 'partner'],
    'B': ['brother', 'brothers', 'bro'], 'Z': ['sister', 'sisters', 'sis'], 'G': ['sibling', 'siblings'],
    'B+': ['elder brother', 'older brother', 'big brother'], 'B-': ['younger brother', 'little brother', 'baby brother'],
    'Z+': ['elder sister', 'older sister', 'big sister'], 'Z-': ['younger sister', 'little sister', 'baby sister'],
    'hB': ['half brother', 'half-brother'], 'hZ': ['half sister', 'half-sister'], 'hG': ['half sibling', 'half-sibling'],
    'sF': ['stepfather', 'step father', 'step-father', 'stepdad', 'step dad'],
    'sM': ['stepmother', 'step mother', 'step-mother', 'stepmom', 'step mom'],
    'sS': ['stepson', 'step son', 'step-son'], 'sD': ['stepdaughter', 'step daughter', 'step-daughter'],
    'sC': ['stepchild', 'step child', 'stepchildren'],
    'sB': ['stepbrother', 'step brother', 'step-brother'], 'sZ': ['stepsister', 'step sister', 'step-sister'],
    'PF': ['grandfather', 'grandpa', 'granddad', 'grandad', 'gramps', 'grandfathers', 'grandpas'],
    'PM': ['grandmother', 'grandma', 'granny', 'gran', 'grandmothers', 'grandmas', 'nanna'],
    'PP': ['grandparent', 'grandparents'],
    'FF': ['paternal grandfather'], 'FM': ['paternal grandmother'],
    'MF': ['maternal grandfather'], 'MM': ['maternal grandmother'],
    'CS': ['grandson', 'grandsons'], 'CD': ['granddaughter', 'granddaughters'], 'CC': ['grandchild', 'grandchildren', 'grandkids'],
    'PB': ['uncle', 'uncles'], 'PZ': ['aunt', 'aunts', 'auntie', 'aunty'],
    'FB': ['paternal uncle'], 'MB': ['maternal uncle'], 'FZ': ['paternal aunt'], 'MZ': ['maternal aunt'],
    'PGC': ['cousin', 'cousins', 'first cousin', 'first cousins'],
    'GS': ['nephew', 'nephews'], 'GD': ['niece', 'nieces'],
    'EF': ['father-in-law', 'father in law'], 'EM': ['mother-in-law', 'mother in law'],
    'EP': ['parents-in-law', 'in-laws', 'in laws'],
    'SW': ['daughter-in-law', 'daughter in law'], 'DH': ['son-in-law', 'son in law'],
    'EB': ['brother-in-law', 'brother in law'], 'EZ': ['sister-in-law', 'sister in law'],
}
# Words with more than one reading in English
EN_ALTERNATIVES = {
    'uncle': ['PB', 'PZH'], 'uncles': ['PB', 'PZH'],
    'aunt': ['PZ', 'PBW'], 'aunts': ['PZ', 'PBW'], 'auntie': ['PZ', 'PBW'], 'aunty': ['PZ', 'PBW'],
    'nephew': ['GS', 'EGS'], 'nephews': ['GS', 'EGS'], 'niece': ['GD', 'EGD'], 'nieces': ['GD', 'EGD'],
    'brother-in-law': ['EB', 'ZH', 'EZH'], 'brother in law': ['EB', 'ZH', 'EZH'],
    'sister-in-law': ['EZ', 'BW', 'EBW'], 'sister in law': ['EZ', 'BW', 'EBW'],
    'paternal uncle': ['FB', 'FZH'], 'maternal uncle': ['MB', 'MZH'],
    'paternal aunt': ['FZ', 'FBW'], 'maternal aunt': ['MZ', 'MBW'],
    'in-laws': ['EP'], 'in laws': ['EP'],
}

HI = {
    'F': ['पिता', 'पापा', 'पिताजी', 'बाप', 'बाबूजी', 'पिता जी'],
    'M': ['माँ', 'माता', 'मम्मी', 'माताजी', 'अम्मा', 'मां', 'माता जी'],
    'P': ['माता-पिता', 'मां-बाप'],
    'S': ['बेटा', 'पुत्र', 'बेटे'], 'D': ['बेटी', 'पुत्री', 'बेटियाँ'], 'C': ['बच्चे', 'संतान', 'बच्चा'],
    'H': ['पति', 'पतिदेव'], 'W': ['पत्नी', 'बीवी', 'घरवाली'],
    'B': ['भाई'], 'B+': ['बड़े भाई', 'भैया', 'भाईसाहब', 'बड़ा भाई'], 'B-': ['छोटा भाई', 'छोटे भाई'],
    'Z': ['बहन'], 'Z+': ['दीदी', 'बड़ी बहन'], 'Z-': ['छोटी बहन'], 'G': ['भाई-बहन'],
    'FF': ['दादा', 'दादाजी', 'दादा जी'], 'FM': ['दादी', 'दादीजी', 'दादी जी'],
    'MF': ['नाना', 'नानाजी', 'नाना जी'], 'MM': ['नानी', 'नानीजी', 'नानी जी'],
    'FFF': ['परदादा'], 'FFM': ['परदादी'], 'MFF': ['परनाना'], 'MFM': ['परनानी'],
    'FB': ['चाचा या ताऊ'], 'FB+': ['ताऊ', 'ताऊजी', 'बड़े पापा', 'ताऊ जी'], 'FB-': ['चाचा', 'चाचाजी', 'काका', 'चाचा जी'],
    'FBW': ['चाची या ताई'], 'FB+W': ['ताई', 'ताईजी', 'बड़ी मम्मी'], 'FB-W': ['चाची', 'चाचीजी', 'काकी'],
    'FZ': ['बुआ', 'फूफी', 'बुआजी'], 'FZH': ['फूफा', 'फूफाजी'],
    'MB': ['मामा', 'मामाजी', 'मामा जी'], 'MBW': ['मामी', 'मामीजी'],
    'MZ': ['मौसी', 'मासी', 'मौसीजी'], 'MZH': ['मौसा', 'मौसाजी'],
    'FBS': ['चचेरे भाई', 'चचेरा भाई'], 'FBD': ['चचेरी बहन'],
    'FZS': ['फुफेरे भाई', 'फुफेरा भाई'], 'FZD': ['फुफेरी बहन'],
    'MBS': ['ममेरे भाई', 'ममेरा भाई'], 'MBD': ['ममेरी बहन'],
    'MZS': ['मौसेरे भाई', 'मौसेरा भाई'], 'MZD': ['मौसेरी बहन'],
    'SS': ['पोता'], 'SD': ['पोती'], 'DS': ['नाती', 'नवासा'], 'DD': ['नातिन', 'नवासी'],
    'SSS': ['परपोता'], 'SSD': ['परपोती'],
    'BS': ['भतीजा'], 'BD': ['भतीजी'], 'ZS': ['भांजा', 'भानजा'], 'ZD': ['भांजी', 'भानजी'],
    'SW': ['बहू'], 'DH': ['दामाद', 'जमाई'],
    'HF': ['ससुर', 'ससुरजी'], 'WF': ['ससुर', 'ससुरजी'], 'HM': ['सास', 'सासुजी'], 'WM': ['सास', 'सासुजी'],
    'BW': ['भाभी', 'भाभीजी'], 'ZH': ['जीजा', 'जीजाजी', 'बहनोई'],
    'WB': ['साला'], 'WZ': ['साली'], 'WBW': ['सलहज'], 'WZH': ['साढ़ू'],
    'HB': ['देवर या जेठ'], 'HB+': ['जेठ', 'जेठजी'], 'HB-': ['देवर'], 'HZ': ['ननद'],
    'HB+W': ['जेठानी'], 'HB-W': ['देवरानी'], 'HZH': ['ननदोई'],
    'sF': ['सौतेले पिता'], 'sM': ['सौतेली माँ'], 'sS': ['सौतेला बेटा'], 'sD': ['सौतेली बेटी'],
    'hB': ['सौतेला भाई'], 'hZ': ['सौतेली बहन'], 'sB': ['सौतेला भाई'], 'sZ': ['सौतेली बहन'],
}

HI_LATN = {
    'F': ['papa', 'pitaji', 'pita', 'baap', 'babuji', 'pappa', 'abba', 'bauji'],
    'M': ['maa', 'mummy', 'mataji', 'mata', 'amma', 'mummi', 'ammi'],
    'P': ['mata-pita', 'maa-baap'],
    'S': ['beta', 'bete', 'putra'], 'D': ['beti', 'betiyan', 'putri'], 'C': ['bachche', 'bacche', 'bachcha'],
    'H': ['pati', 'patidev'], 'W': ['patni', 'biwi', 'gharwali'],
    'B': ['bhai'], 'B+': ['bhaiya', 'bade bhai', 'bhaisahab', 'bhaiyya'], 'B-': ['chhota bhai', 'chote bhai', 'chhote bhai'],
    'Z': ['behen', 'bahan', 'behan'], 'Z+': ['didi', 'badi behen', 'badi bahan'], 'Z-': ['chhoti behen', 'choti behen', 'chhoti bahan'],
    'G': ['bhai-behen', 'bhai behen'],
    'FF': ['dada', 'dadaji', 'dada ji'], 'FM': ['dadi', 'dadiji', 'dadi ji'],
    'MF': ['nana', 'nanaji', 'nana ji'], 'MM': ['nani', 'naniji', 'nani ji'],
    'FFF': ['pardada'], 'FFM': ['pardadi'], 'MFF': ['parnana'], 'MFM': ['parnani'],
    'FB': ['chacha ya tau'], 'FB+': ['tau', 'tauji', 'tau ji', 'bade papa'], 'FB-': ['chacha', 'chachu', 'chachaji', 'kaka'],
    'FBW': ['chachi ya tai'], 'FB+W': ['tai', 'taiji', 'badi mummy'], 'FB-W': ['chachi', 'chachiji', 'kaki'],
    'FZ': ['bua', 'buaji', 'phuphi', 'phuphu', 'bhua'], 'FZH': ['phupha', 'fufa', 'phuphaji', 'fufaji'],
    'MB': ['mama', 'mamaji', 'mama ji', 'mamu'], 'MBW': ['mami', 'mamiji'],
    'MZ': ['mausi', 'masi', 'mausiji', 'maasi'], 'MZH': ['mausa', 'mausaji', 'masad'],
    'FBS': ['chachera bhai', 'chachere bhai'], 'FBD': ['chacheri behen', 'chacheri bahan'],
    'FZS': ['phuphera bhai', 'fufera bhai'], 'FZD': ['phupheri behen', 'fuferi behen'],
    'MBS': ['mamera bhai', 'mamere bhai'], 'MBD': ['mameri behen', 'mameri bahan'],
    'MZS': ['mausera bhai', 'mausere bhai'], 'MZD': ['mauseri behen', 'mauseri bahan'],
    'SS': ['pota'], 'SD': ['poti'], 'DS': ['nati', 'nawasa'], 'DD': ['natin', 'nawasi'],
    'SSS': ['parpota'], 'SSD': ['parpoti'],
    'BS': ['bhatija', 'bhateeja'], 'BD': ['bhatiji', 'bhateeji'], 'ZS': ['bhanja', 'bhaanja'], 'ZD': ['bhanji', 'bhaanji'],
    'SW': ['bahu'], 'DH': ['damad', 'jamai', 'damaad'],
    'HF': ['sasur', 'sasurji', 'sasur ji'], 'WF': ['sasur', 'sasurji'], 'HM': ['saas', 'sasuji', 'saasu ma'], 'WM': ['saas', 'sasuji'],
    'BW': ['bhabhi', 'bhabhiji', 'bhabi'], 'ZH': ['jija', 'jijaji', 'jiju', 'behnoi', 'bahnoi'],
    'WB': ['sala', 'saala'], 'WZ': ['sali', 'saali'], 'WBW': ['salhaj'], 'WZH': ['sadhu', 'saadhu'],
    'HB': ['devar ya jeth'], 'HB+': ['jeth', 'jethji'], 'HB-': ['devar', 'dewar'], 'HZ': ['nanad', 'nanand'],
    'HB+W': ['jethani'], 'HB-W': ['devrani', 'dewrani'], 'HZH': ['nandoi'],
    'sF': ['sautele papa', 'sautela baap'], 'sM': ['sauteli maa'], 'sS': ['sautela beta'], 'sD': ['sauteli beti'],
    'hB': ['sautela bhai'], 'hZ': ['sauteli behen'], 'sB': ['sautela bhai'], 'sZ': ['sauteli behen'],
}

MR = {
    'F': ['वडील', 'बाबा', 'पप्पा'], 'M': ['आई', 'मम्मी'],
    'S': ['मुलगा'], 'D': ['मुलगी'], 'H': ['नवरा', 'पती'], 'W': ['बायको', 'पत्नी'],
    'B': ['भाऊ'], 'B+': ['दादा', 'मोठा भाऊ'], 'B-': ['धाकटा भाऊ', 'लहान भाऊ'],
    'Z': ['बहीण'], 'Z+': ['ताई', 'मोठी बहीण'], 'Z-': ['धाकटी बहीण', 'लहान बहीण'],
    'FF': ['आजोबा'], 'MF': ['आजोबा'], 'FM': ['आजी'], 'MM': ['आजी'],
    'FFF': ['पणजोबा'], 'MFF': ['पणजोबा'], 'FFM': ['पणजी'], 'MFM': ['पणजी'],
    'FB': ['काका'], 'FBW': ['काकू'], 'FZ': ['आत्या'], 'MB': ['मामा'], 'MBW': ['मामी'], 'MZ': ['मावशी'],
    'SS': ['नातू'], 'DS': ['नातू'], 'SD': ['नात'], 'DD': ['नात'],
    'BS': ['पुतण्या'], 'BD': ['पुतणी'], 'ZS': ['भाचा'], 'ZD': ['भाची'],
    'SW': ['सून'], 'DH': ['जावई'],
    'HF': ['सासरे'], 'WF': ['सासरे'], 'HM': ['सासू'], 'WM': ['सासू'],
    'BW': ['वहिनी'], 'ZH': ['मेहुणा'], 'WB': ['मेहुणा'], 'WZ': ['मेहुणी'], 'HB': ['दीर'], 'HZ': ['नणंद'],
}

BN = {
    'F': ['বাবা'], 'M': ['মা'], 'S': ['ছেলে'], 'D': ['মেয়ে'], 'H': ['স্বামী'], 'W': ['স্ত্রী', 'বউ'],
    'B': ['ভাই'], 'B+': ['দাদা'], 'B-': ['ছোট ভাই'], 'Z': ['বোন'], 'Z+': ['দিদি'], 'Z-': ['ছোট বোন'],
    'FF': ['ঠাকুরদা', 'ঠাকুরদাদা'], 'FM': ['ঠাকুমা', 'ঠাকুরমা'], 'MF': ['দাদু'], 'MM': ['দিদিমা'],
    'FB+': ['জেঠু', 'জেঠামশাই', 'জ্যাঠা'], 'FB-': ['কাকা'], 'FB+W': ['জেঠিমা'], 'FB-W': ['কাকিমা'],
    'FZ': ['পিসি', 'পিসিমা'], 'FZH': ['পিসেমশাই'],
    'MB': ['মামা'], 'MBW': ['মামি', 'মামিমা'], 'MZ': ['মাসি', 'মাসিমা'], 'MZH': ['মেসোমশাই', 'মেসো'],
    'SS': ['নাতি'], 'DS': ['নাতি'], 'SD': ['নাতনি'], 'DD': ['নাতনি'],
    'BS': ['ভাইপো'], 'BD': ['ভাইঝি'], 'ZS': ['ভাগ্নে'], 'ZD': ['ভাগ্নী'],
    'SW': ['বৌমা'], 'DH': ['জামাই'],
    'HF': ['শ্বশুর'], 'WF': ['শ্বশুর'], 'HM': ['শাশুড়ি'], 'WM': ['শাশুড়ি'],
    'B+W': ['বৌদি'], 'Z+H': ['জামাইবাবু'], 'WB': ['শালা'], 'WZ': ['শালী'],
    'HB+': ['ভাসুর'], 'HB-': ['দেওর'], 'HZ': ['ননদ'],
}

TA = {
    'F': ['அப்பா', 'தந்தை'], 'M': ['அம்மா', 'தாய்'], 'S': ['மகன்'], 'D': ['மகள்'],
    'H': ['கணவர்', 'கணவன்'], 'W': ['மனைவி'],
    'B': ['சகோதரன்'], 'B+': ['அண்ணன்', 'அண்ணா'], 'B-': ['தம்பி'],
    'Z': ['சகோதரி'], 'Z+': ['அக்கா'], 'Z-': ['தங்கை'],
    'FF': ['தாத்தா'], 'MF': ['தாத்தா'], 'FM': ['பாட்டி'], 'MM': ['பாட்டி'],
    'FB+': ['பெரியப்பா'], 'FB-': ['சித்தப்பா'], 'FB+W': ['பெரியம்மா'], 'FB-W': ['சித்தி'],
    'MZ+': ['பெரியம்மா'], 'MZ-': ['சித்தி'], 'MZ+H': ['பெரியப்பா'], 'MZ-H': ['சித்தப்பா'],
    'FZ': ['அத்தை'], 'FZH': ['மாமா'], 'MB': ['மாமா'], 'MBW': ['மாமி'],
    'SS': ['பேரன்'], 'DS': ['பேரன்'], 'SD': ['பேத்தி'], 'DD': ['பேத்தி'],
    'SW': ['மருமகள்'], 'DH': ['மருமகன்'],
    'HF': ['மாமனார்'], 'WF': ['மாமனார்'], 'HM': ['மாமியார்'], 'WM': ['மாமியார்'],
    'B+W': ['அண்ணி'],
}

TE = {
    'F': ['నాన్న', 'నాన్నగారు', 'తండ్రి'], 'M': ['అమ్మ', 'తల్లి'], 'S': ['కొడుకు'], 'D': ['కూతురు'],
    'H': ['భర్త'], 'W': ['భార్య'],
    'B+': ['అన్నయ్య', 'అన్న'], 'B-': ['తమ్ముడు'], 'Z+': ['అక్క'], 'Z-': ['చెల్లెలు', 'చెల్లి'],
    'FF': ['తాతయ్య', 'తాత'], 'MF': ['తాతయ్య', 'తాత'], 'FM': ['నానమ్మ'], 'MM': ['అమ్మమ్మ'],
    'FB+': ['పెదనాన్న'], 'FB-': ['బాబాయ్', 'చిన్నాన్న'], 'FB+W': ['పెద్దమ్మ'], 'FB-W': ['పిన్ని'],
    'MZ+': ['పెద్దమ్మ'], 'MZ-': ['పిన్ని'],
    'FZ': ['అత్తయ్య', 'అత్త'], 'FZH': ['మామయ్య'], 'MB': ['మామయ్య', 'మామ'], 'MBW': ['అత్తయ్య'],
    'SS': ['మనవడు'], 'DS': ['మనవడు'], 'SD': ['మనవరాలు'], 'DD': ['మనవరాలు'],
    'SW': ['కోడలు'], 'DH': ['అల్లుడు'],
    'HF': ['మామగారు'], 'WF': ['మామగారు'], 'HM': ['అత్తగారు'], 'WM': ['అత్తగారు'],
    'B+W': ['వదిన'], 'Z+H': ['బావ'],
}

GU = {
    'F': ['પિતા', 'પપ્પા', 'બાપુજી'], 'M': ['માતા', 'મમ્મી'], 'S': ['દીકરો', 'પુત્ર'], 'D': ['દીકરી', 'પુત્રી'],
    'H': ['પતિ'], 'W': ['પત્ની'],
    'B': ['ભાઈ'], 'B+': ['મોટાભાઈ', 'મોટા ભાઈ'], 'B-': ['નાનો ભાઈ'],
    'Z': ['બહેન'], 'Z+': ['મોટીબહેન', 'મોટી બહેન'], 'Z-': ['નાની બહેન'],
    'FF': ['દાદા'], 'FM': ['દાદી'], 'MF': ['નાના'], 'MM': ['નાની'],
    'FB': ['કાકા'], 'FBW': ['કાકી'], 'FZ': ['ફોઈ'], 'FZH': ['ફુવા'],
    'MB': ['મામા'], 'MBW': ['મામી'], 'MZ': ['માસી'], 'MZH': ['માસા'],
    'SS': ['પૌત્ર'], 'SD': ['પૌત્રી'], 'DS': ['દોહિત્ર'], 'DD': ['દોહિત્રી'],
    'BS': ['ભત્રીજો'], 'BD': ['ભત્રીજી'], 'ZS': ['ભાણેજ'], 'ZD': ['ભાણેજ'],
    'SW': ['વહુ', 'પુત્રવધૂ'], 'DH': ['જમાઈ'],
    'HF': ['સસરા'], 'WF': ['સસરા'], 'HM': ['સાસુ'], 'WM': ['સાસુ'],
    'BW': ['ભાભી'], 'ZH': ['બનેવી'], 'WB': ['સાળો'], 'WZ': ['સાળી'],
    'HB+': ['જેઠ'], 'HB-': ['દિયર'], 'HZ': ['નણંદ'],
}

PA = {
    'F': ['ਪਿਤਾ', 'ਪਿਓ', 'ਬਾਪੂ'], 'M': ['ਮਾਂ', 'ਮਾਤਾ'], 'S': ['ਪੁੱਤਰ', 'ਪੁੱਤ'], 'D': ['ਧੀ'],
    'H': ['ਪਤੀ'], 'W': ['ਪਤਨੀ'],
    'B': ['ਭਰਾ'], 'B+': ['ਵੱਡਾ ਭਰਾ'], 'B-': ['ਛੋਟਾ ਭਰਾ'], 'Z': ['ਭੈਣ'], 'Z+': ['ਵੱਡੀ ਭੈਣ'], 'Z-': ['ਛੋਟੀ ਭੈਣ'],
    'FF': ['ਦਾਦਾ'], 'FM': ['ਦਾਦੀ'], 'MF': ['ਨਾਨਾ'], 'MM': ['ਨਾਨੀ'],
    'FB+': ['ਤਾਇਆ'], 'FB-': ['ਚਾਚਾ'], 'FB+W': ['ਤਾਈ'], 'FB-W': ['ਚਾਚੀ'],
    'FZ': ['ਭੂਆ'], 'FZH': ['ਫੁੱਫੜ'], 'MB': ['ਮਾਮਾ'], 'MBW': ['ਮਾਮੀ'], 'MZ': ['ਮਾਸੀ'], 'MZH': ['ਮਾਸੜ'],
    'SS': ['ਪੋਤਾ'], 'SD': ['ਪੋਤੀ'], 'DS': ['ਦੋਹਤਾ'], 'DD': ['ਦੋਹਤੀ'],
    'BS': ['ਭਤੀਜਾ'], 'BD': ['ਭਤੀਜੀ'], 'ZS': ['ਭਾਣਜਾ'], 'ZD': ['ਭਾਣਜੀ'],
    'SW': ['ਨੂੰਹ'], 'DH': ['ਜਵਾਈ'],
    'HF': ['ਸਹੁਰਾ'], 'WF': ['ਸਹੁਰਾ'], 'HM': ['ਸੱਸ'], 'WM': ['ਸੱਸ'],
    'BW': ['ਭਰਜਾਈ', 'ਭਾਬੀ'], 'ZH': ['ਜੀਜਾ'], 'WB': ['ਸਾਲਾ'], 'WZ': ['ਸਾਲੀ'],
    'HB+': ['ਜੇਠ'], 'HB-': ['ਦਿਓਰ'], 'HZ': ['ਨਣਦ'],
}

TERMS = {'hi': HI, 'hi-Latn': HI_LATN, 'mr': MR, 'bn': BN, 'ta': TA, 'te': TE, 'gu': GU, 'pa': PA}

# One-step words for building a description of a long relation ("पिता → भाई → पत्नी")
STEP_WORDS = {
    'en': {'F': 'father', 'M': 'mother', 'P': 'parent', 'S': 'son', 'D': 'daughter', 'C': 'child',
           'H': 'husband', 'W': 'wife', 'E': 'spouse', 'B': 'brother', 'Z': 'sister', 'G': 'sibling'},
    'hi': {'F': 'पिता', 'M': 'माँ', 'P': 'माता/पिता', 'S': 'बेटा', 'D': 'बेटी', 'C': 'संतान',
           'H': 'पति', 'W': 'पत्नी', 'E': 'जीवनसाथी', 'B': 'भाई', 'Z': 'बहन', 'G': 'भाई/बहन'},
    'hi-Latn': {'F': 'papa', 'M': 'maa', 'P': 'mata/pita', 'S': 'beta', 'D': 'beti', 'C': 'santan',
                'H': 'pati', 'W': 'patni', 'E': 'jeevansathi', 'B': 'bhai', 'Z': 'behen', 'G': 'bhai/behen'},
    'mr': {'F': 'वडील', 'M': 'आई', 'P': 'आई/वडील', 'S': 'मुलगा', 'D': 'मुलगी', 'C': 'अपत्य',
           'H': 'नवरा', 'W': 'बायको', 'E': 'जोडीदार', 'B': 'भाऊ', 'Z': 'बहीण', 'G': 'भावंड'},
    'bn': {'F': 'বাবা', 'M': 'মা', 'P': 'বাবা/মা', 'S': 'ছেলে', 'D': 'মেয়ে', 'C': 'সন্তান',
           'H': 'স্বামী', 'W': 'স্ত্রী', 'E': 'জীবনসঙ্গী', 'B': 'ভাই', 'Z': 'বোন', 'G': 'ভাইবোন'},
    'ta': {'F': 'அப்பா', 'M': 'அம்மா', 'P': 'பெற்றோர்', 'S': 'மகன்', 'D': 'மகள்', 'C': 'குழந்தை',
           'H': 'கணவர்', 'W': 'மனைவி', 'E': 'துணை', 'B': 'சகோதரன்', 'Z': 'சகோதரி', 'G': 'உடன்பிறப்பு'},
    'te': {'F': 'నాన్న', 'M': 'అమ్మ', 'P': 'తల్లిదండ్రి', 'S': 'కొడుకు', 'D': 'కూతురు', 'C': 'బిడ్డ',
           'H': 'భర్త', 'W': 'భార్య', 'E': 'జీవిత భాగస్వామి', 'B': 'సోదరుడు', 'Z': 'సోదరి', 'G': 'తోబుట్టువు'},
    'gu': {'F': 'પિતા', 'M': 'માતા', 'P': 'માતા/પિતા', 'S': 'દીકરો', 'D': 'દીકરી', 'C': 'સંતાન',
           'H': 'પતિ', 'W': 'પત્ની', 'E': 'જીવનસાથી', 'B': 'ભાઈ', 'Z': 'બહેન', 'G': 'ભાઈ/બહેન'},
    'pa': {'F': 'ਪਿਤਾ', 'M': 'ਮਾਂ', 'P': 'ਮਾਂ/ਪਿਤਾ', 'S': 'ਪੁੱਤਰ', 'D': 'ਧੀ', 'C': 'ਬੱਚਾ',
           'H': 'ਪਤੀ', 'W': 'ਪਤਨੀ', 'E': 'ਜੀਵਨ ਸਾਥੀ', 'B': 'ਭਰਾ', 'Z': 'ਭੈਣ', 'G': 'ਭੈਣ/ਭਰਾ'},
}

# Reply sentences. {poss} is "your" / "Ramesh's" in the right form for the relative's sex.
REPLIES = {
    'en': {
        'relate': '{name} is {poss} {term}.',
        'find': '{Poss} {term}: {names}',
        'none': "I couldn't find {poss} {term} in the family tree.",
        'not_related': "I couldn't find a family connection between {name} and {other}.",
        'self': "That's {other}.",
        'unknown_person': "I couldn't find anyone named {name} in your family.",
        'ambiguous_person': 'There is more than one {name}: {options}. Which one do you mean?',
        'ambiguous_step': 'Which one? {options}',
        'add_plan': 'Add {name} as {poss} {term}?',
        'placeholder': "{Poss} {role} isn't in the tree yet, so I'll add an \"Unknown\" {role} to connect them.",
        'added': 'Added {name} as {poss} {term}.',
        'already': '{name} is already {poss} {term}.',
        'slot_taken': '{Poss} {term} is already in the tree ({existing}). If that is wrong, fix it on the profile first.',
        'missing_step': "{Poss} {role} isn't in the tree yet. Add them first, for example: \"my {role_en} is <name>\".",
        'cancelled': 'Okay, nothing was changed.',
        'nothing_pending': 'There is nothing waiting to be confirmed.',
        'no_profile': "Your account isn't linked to a person in the tree yet, so I can't tell who \"you\" are.",
        'help': 'Try: "who is my great-grandfather?", "what is Priya to me?", or "my father\'s brother is Ramesh".',
        'you': 'you', 'your': 'your',
    },
    'hi': {
        'relate': '{name} {poss} {term} हैं।',
        'find': '{poss} {term}: {names}',
        'none': 'परिवार वृक्ष में {poss} {term} नहीं मिले।',
        'not_related': '{name} और {other} के बीच कोई पारिवारिक संबंध नहीं मिला।',
        'self': 'ये {other} हैं।',
        'unknown_person': 'आपके परिवार में {name} नाम का कोई नहीं मिला।',
        'ambiguous_person': '{name} नाम के एक से ज़्यादा लोग हैं: {options}। आपका मतलब किससे है?',
        'ambiguous_step': 'कौन से? {options}',
        'add_plan': '{name} को {poss} {term} के रूप में जोड़ें?',
        'placeholder': '{poss} {role} अभी वृक्ष में नहीं हैं, इसलिए जोड़ने के लिए एक "Unknown" {role} भी जोड़ा जाएगा।',
        'added': '{name} को {poss} {term} के रूप में जोड़ दिया।',
        'already': '{name} पहले से {poss} {term} हैं।',
        'slot_taken': '{poss} {term} पहले से वृक्ष में हैं ({existing})। अगर यह गलत है, तो पहले प्रोफ़ाइल में ठीक करें।',
        'missing_step': '{poss} {role} अभी वृक्ष में नहीं हैं। पहले उन्हें जोड़ें, जैसे: "मेरे {role} का नाम ... है"।',
        'cancelled': 'ठीक है, कुछ नहीं जोड़ा गया।',
        'nothing_pending': 'पुष्टि के लिए कुछ बाकी नहीं है।',
        'no_profile': 'आपका खाता अभी वृक्ष के किसी व्यक्ति से जुड़ा नहीं है, इसलिए "आप" कौन हैं यह पता नहीं।',
        'help': 'पूछ कर देखें: "मेरे परदादा कौन हैं?", "प्रिया मेरी क्या लगती है?", या "मेरे चाचा का नाम रमेश है"।',
        'you': 'आप', 'your': 'आपके',
    },
    'hi-Latn': {
        'relate': '{name} {poss} {term} hain.',
        'find': '{poss} {term}: {names}',
        'none': 'Family tree mein {poss} {term} nahi mile.',
        'not_related': '{name} aur {other} ke beech koi rishta nahi mila.',
        'self': 'Ye {other} hain.',
        'unknown_person': 'Aapke parivaar mein {name} naam ka koi nahi mila.',
        'ambiguous_person': '{name} naam ke ek se zyada log hain: {options}. Aapka matlab kis se hai?',
        'ambiguous_step': 'Kaun se? {options}',
        'add_plan': '{name} ko {poss} {term} ke roop mein jodein?',
        'placeholder': '{poss} {role} abhi tree mein nahi hain, isliye jodne ke liye ek "Unknown" {role} bhi joda jayega.',
        'added': '{name} ko {poss} {term} ke roop mein jod diya.',
        'already': '{name} pehle se {poss} {term} hain.',
        'slot_taken': '{poss} {term} pehle se tree mein hain ({existing}). Agar ye galat hai to pehle profile mein theek karein.',
        'missing_step': '{poss} {role} abhi tree mein nahi hain. Pehle unhe jodiye, jaise: "mere {role} ka naam ... hai".',
        'cancelled': 'Theek hai, kuch nahi joda gaya.',
        'nothing_pending': 'Confirm karne ke liye kuch baaki nahi hai.',
        'no_profile': 'Aapka account abhi tree ke kisi vyakti se juda nahi hai.',
        'help': 'Poochh kar dekhiye: "mere pardada kaun hain?", "Priya meri kya lagti hai?", ya "mere chacha ka naam Ramesh hai".',
        'you': 'aap', 'your': 'aapke',
    },
    'mr': {
        'relate': '{name} {poss} {term} आहेत.',
        'find': '{poss} {term}: {names}',
        'none': 'कुटुंब वृक्षात {poss} {term} सापडले नाहीत.',
        'not_related': '{name} आणि {other} यांच्यात नाते सापडले नाही.',
        'self': 'हे {other} आहेत.',
        'unknown_person': 'तुमच्या कुटुंबात {name} नावाचे कोणी सापडले नाही.',
        'ambiguous_person': '{name} नावाचे एकापेक्षा जास्त लोक आहेत: {options}. तुम्हाला कोण म्हणायचे आहे?',
        'ambiguous_step': 'कोणते? {options}',
        'add_plan': '{name} यांना {poss} {term} म्हणून जोडायचे?',
        'placeholder': '{poss} {role} अजून वृक्षात नाहीत, म्हणून जोडण्यासाठी एक "Unknown" {role} जोडले जातील.',
        'added': '{name} यांना {poss} {term} म्हणून जोडले.',
        'already': '{name} आधीच {poss} {term} आहेत.',
        'slot_taken': '{poss} {term} आधीच वृक्षात आहेत ({existing}).',
        'missing_step': '{poss} {role} अजून वृक्षात नाहीत. आधी त्यांना जोडा.',
        'cancelled': 'ठीक आहे, काहीही जोडले नाही.',
        'nothing_pending': 'पुष्टी करण्यासाठी काहीही बाकी नाही.',
        'no_profile': 'तुमचे खाते अजून वृक्षातील व्यक्तीशी जोडलेले नाही.',
        'help': 'विचारून पहा: "माझे आजोबा कोण आहेत?" किंवा "माझ्या काकांचे नाव रमेश आहे".',
        'you': 'तुम्ही', 'your': 'तुमचे',
    },
    'bn': {
        'relate': '{name} {poss} {term}।',
        'find': '{poss} {term}: {names}',
        'none': 'পারিবারিক গাছে {poss} {term} খুঁজে পাওয়া যায়নি।',
        'not_related': '{name} এবং {other}-এর মধ্যে কোনো সম্পর্ক পাওয়া যায়নি।',
        'self': 'ইনি {other}।',
        'unknown_person': 'আপনার পরিবারে {name} নামে কাউকে পাওয়া যায়নি।',
        'ambiguous_person': '{name} নামে একাধিক জন আছেন: {options}। আপনি কার কথা বলছেন?',
        'ambiguous_step': 'কোনজন? {options}',
        'add_plan': '{name}-কে {poss} {term} হিসেবে যোগ করব?',
        'placeholder': '{poss} {role} এখনও গাছে নেই, তাই যুক্ত করতে একজন "Unknown" {role} যোগ করা হবে।',
        'added': '{name}-কে {poss} {term} হিসেবে যোগ করা হয়েছে।',
        'already': '{name} ইতিমধ্যেই {poss} {term}।',
        'slot_taken': '{poss} {term} ইতিমধ্যেই গাছে আছেন ({existing})।',
        'missing_step': '{poss} {role} এখনও গাছে নেই। আগে তাঁকে যোগ করুন।',
        'cancelled': 'ঠিক আছে, কিছু যোগ করা হয়নি।',
        'nothing_pending': 'নিশ্চিত করার মতো কিছু নেই।',
        'no_profile': 'আপনার অ্যাকাউন্ট এখনও গাছের কোনো ব্যক্তির সাথে যুক্ত নয়।',
        'help': 'জিজ্ঞাসা করুন: "আমার ঠাকুরদা কে?" বা "আমার কাকার নাম রমেশ"।',
        'you': 'আপনি', 'your': 'আপনার',
    },
    'ta': {
        'relate': '{name} {poss} {term}.',
        'find': '{poss} {term}: {names}',
        'none': 'குடும்ப மரத்தில் {poss} {term} இல்லை.',
        'not_related': '{name} மற்றும் {other} இடையே உறவு கிடைக்கவில்லை.',
        'self': 'இவர் {other}.',
        'unknown_person': 'உங்கள் குடும்பத்தில் {name} என்ற பெயரில் யாரும் இல்லை.',
        'ambiguous_person': '{name} என்ற பெயரில் பலர் உள்ளனர்: {options}. யாரைக் குறிப்பிடுகிறீர்கள்?',
        'ambiguous_step': 'எவர்? {options}',
        'add_plan': '{name} அவர்களை {poss} {term} ஆகச் சேர்க்கவா?',
        'placeholder': '{poss} {role} இன்னும் மரத்தில் இல்லை, எனவே இணைக்க ஒரு "Unknown" {role} சேர்க்கப்படும்.',
        'added': '{name} அவர்கள் {poss} {term} ஆகச் சேர்க்கப்பட்டார்.',
        'already': '{name} ஏற்கனவே {poss} {term}.',
        'slot_taken': '{poss} {term} ஏற்கனவே மரத்தில் உள்ளார் ({existing}).',
        'missing_step': '{poss} {role} இன்னும் மரத்தில் இல்லை. முதலில் அவரைச் சேர்க்கவும்.',
        'cancelled': 'சரி, எதுவும் சேர்க்கப்படவில்லை.',
        'nothing_pending': 'உறுதிப்படுத்த எதுவும் இல்லை.',
        'no_profile': 'உங்கள் கணக்கு இன்னும் மரத்தில் உள்ள நபருடன் இணைக்கப்படவில்லை.',
        'help': 'கேளுங்கள்: "என் தாத்தா யார்?" அல்லது "என் சித்தப்பா பெயர் ரமேஷ்".',
        'you': 'நீங்கள்', 'your': 'உங்கள்',
    },
    'te': {
        'relate': '{name} {poss} {term}.',
        'find': '{poss} {term}: {names}',
        'none': 'కుటుంబ వృక్షంలో {poss} {term} కనిపించలేదు.',
        'not_related': '{name} మరియు {other} మధ్య బంధుత్వం కనిపించలేదు.',
        'self': 'వీరు {other}.',
        'unknown_person': 'మీ కుటుంబంలో {name} అనే పేరుతో ఎవరూ లేరు.',
        'ambiguous_person': '{name} అనే పేరుతో ఒకరికంటే ఎక్కువ మంది ఉన్నారు: {options}. మీరు ఎవరి గురించి అడుగుతున్నారు?',
        'ambiguous_step': 'ఎవరు? {options}',
        'add_plan': '{name} గారిని {poss} {term}గా చేర్చాలా?',
        'placeholder': '{poss} {role} ఇంకా వృక్షంలో లేరు, కాబట్టి కలపడానికి ఒక "Unknown" {role} చేర్చబడతారు.',
        'added': '{name} గారిని {poss} {term}గా చేర్చాము.',
        'already': '{name} ఇప్పటికే {poss} {term}.',
        'slot_taken': '{poss} {term} ఇప్పటికే వృక్షంలో ఉన్నారు ({existing}).',
        'missing_step': '{poss} {role} ఇంకా వృక్షంలో లేరు. ముందు వారిని చేర్చండి.',
        'cancelled': 'సరే, ఏమీ చేర్చలేదు.',
        'nothing_pending': 'నిర్ధారించడానికి ఏమీ లేదు.',
        'no_profile': 'మీ ఖాతా ఇంకా వృక్షంలోని వ్యక్తితో అనుసంధానం కాలేదు.',
        'help': 'అడగండి: "మా తాతయ్య ఎవరు?" లేదా "మా బాబాయ్ పేరు రమేష్".',
        'you': 'మీరు', 'your': 'మీ',
    },
    'gu': {
        'relate': '{name} {poss} {term} છે.',
        'find': '{poss} {term}: {names}',
        'none': 'કુટુંબ વૃક્ષમાં {poss} {term} મળ્યા નથી.',
        'not_related': '{name} અને {other} વચ્ચે કોઈ સંબંધ મળ્યો નથી.',
        'self': 'આ {other} છે.',
        'unknown_person': 'તમારા પરિવારમાં {name} નામની કોઈ વ્યક્તિ મળી નથી.',
        'ambiguous_person': '{name} નામના એકથી વધુ લોકો છે: {options}. તમે કોની વાત કરો છો?',
        'ambiguous_step': 'કયા? {options}',
        'add_plan': '{name}ને {poss} {term} તરીકે ઉમેરું?',
        'placeholder': '{poss} {role} હજી વૃક્ષમાં નથી, તેથી જોડવા માટે એક "Unknown" {role} ઉમેરાશે.',
        'added': '{name}ને {poss} {term} તરીકે ઉમેર્યા.',
        'already': '{name} પહેલેથી {poss} {term} છે.',
        'slot_taken': '{poss} {term} પહેલેથી વૃક્ષમાં છે ({existing}).',
        'missing_step': '{poss} {role} હજી વૃક્ષમાં નથી. પહેલા તેમને ઉમેરો.',
        'cancelled': 'ઠીક છે, કંઈ ઉમેર્યું નથી.',
        'nothing_pending': 'પુષ્ટિ કરવા માટે કંઈ બાકી નથી.',
        'no_profile': 'તમારું ખાતું હજી વૃક્ષની કોઈ વ્યક્તિ સાથે જોડાયેલું નથી.',
        'help': 'પૂછો: "મારા દાદા કોણ છે?" અથવા "મારા કાકાનું નામ રમેશ છે".',
        'you': 'તમે', 'your': 'તમારા',
    },
    'pa': {
        'relate': '{name} {poss} {term} ਹਨ।',
        'find': '{poss} {term}: {names}',
        'none': 'ਪਰਿਵਾਰਕ ਰੁੱਖ ਵਿੱਚ {poss} {term} ਨਹੀਂ ਮਿਲੇ।',
        'not_related': '{name} ਅਤੇ {other} ਵਿਚਕਾਰ ਕੋਈ ਰਿਸ਼ਤਾ ਨਹੀਂ ਮਿਲਿਆ।',
        'self': 'ਇਹ {other} ਹਨ।',
        'unknown_person': 'ਤੁਹਾਡੇ ਪਰਿਵਾਰ ਵਿੱਚ {name} ਨਾਮ ਦਾ ਕੋਈ ਨਹੀਂ ਮਿਲਿਆ।',
        'ambiguous_person': '{name} ਨਾਮ ਦੇ ਇੱਕ ਤੋਂ ਵੱਧ ਲੋਕ ਹਨ: {options}। ਤੁਹਾਡਾ ਮਤਲਬ ਕਿਸ ਤੋਂ ਹੈ?',
        'ambiguous_step': 'ਕਿਹੜੇ? {options}',
        'add_plan': '{name} ਨੂੰ {poss} {term} ਵਜੋਂ ਜੋੜੀਏ?',
        'placeholder': '{poss} {role} ਹਾਲੇ ਰੁੱਖ ਵਿੱਚ ਨਹੀਂ ਹਨ, ਇਸ ਲਈ ਜੋੜਨ ਲਈ ਇੱਕ "Unknown" {role} ਵੀ ਜੋੜਿਆ ਜਾਵੇਗਾ।',
        'added': '{name} ਨੂੰ {poss} {term} ਵਜੋਂ ਜੋੜ ਦਿੱਤਾ।',
        'already': '{name} ਪਹਿਲਾਂ ਹੀ {poss} {term} ਹਨ।',
        'slot_taken': '{poss} {term} ਪਹਿਲਾਂ ਹੀ ਰੁੱਖ ਵਿੱਚ ਹਨ ({existing})।',
        'missing_step': '{poss} {role} ਹਾਲੇ ਰੁੱਖ ਵਿੱਚ ਨਹੀਂ ਹਨ। ਪਹਿਲਾਂ ਉਹਨਾਂ ਨੂੰ ਜੋੜੋ।',
        'cancelled': 'ਠੀਕ ਹੈ, ਕੁਝ ਨਹੀਂ ਜੋੜਿਆ।',
        'nothing_pending': 'ਪੁਸ਼ਟੀ ਕਰਨ ਲਈ ਕੁਝ ਨਹੀਂ ਹੈ।',
        'no_profile': 'ਤੁਹਾਡਾ ਖਾਤਾ ਹਾਲੇ ਰੁੱਖ ਦੇ ਕਿਸੇ ਵਿਅਕਤੀ ਨਾਲ ਨਹੀਂ ਜੁੜਿਆ।',
        'help': 'ਪੁੱਛੋ: "ਮੇਰੇ ਦਾਦਾ ਕੌਣ ਹਨ?" ਜਾਂ "ਮੇਰੇ ਚਾਚੇ ਦਾ ਨਾਮ ਰਮੇਸ਼ ਹੈ"।',
        'you': 'ਤੁਸੀਂ', 'your': 'ਤੁਹਾਡੇ',
    },
}


def possessive(lang: str, owner_name, sex) -> str:
    """'your' / "Ramesh's" in the form that agrees with the relative's sex (M/F/None)."""
    female = sex == 'F'
    if owner_name is None:
        return {
            'en': 'your', 'hi': 'आपकी' if female else 'आपके', 'hi-Latn': 'aapki' if female else 'aapke',
            'mr': 'तुमच्या' if female else 'तुमचे', 'bn': 'আপনার', 'ta': 'உங்கள்', 'te': 'మీ',
            'gu': 'તમારી' if female else 'તમારા', 'pa': 'ਤੁਹਾਡੀ' if female else 'ਤੁਹਾਡੇ',
        }.get(lang, 'your')
    n = owner_name
    return {
        'en': f"{n}'s", 'hi': f'{n} की' if female else f'{n} के', 'hi-Latn': f'{n} ki' if female else f'{n} ke',
        'mr': f'{n} यांच्या' if female else f'{n} यांचे', 'bn': f'{n}-এর', 'ta': f'{n}-இன்', 'te': f'{n} యొక్క',
        'gu': f'{n}ની' if female else f'{n}ના', 'pa': f'{n} ਦੀ' if female else f'{n} ਦੇ',
    }.get(lang, f"{n}'s")


def reply(lang: str, key: str, **values) -> str:
    table = REPLIES.get(lang) or REPLIES['en']
    text = table.get(key) or REPLIES['en'][key]
    poss = values.get('poss', '')
    values.setdefault('Poss', poss[:1].upper() + poss[1:] if poss else poss)
    return text.format_map(_Blank(values))


class _Blank(dict):
    def __missing__(self, key):
        return ''
