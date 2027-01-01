"""Fixed replies to customers, in their own language.

Case results use templates, not the LLM: amounts are always right, nothing
private can slip in, and they cost nothing.
"""

from __future__ import annotations

TEXTS: dict[str, dict[str, str]] = {
    "recovered": {
        "en": "We traced your stolen {stolen} Tk and froze all of it, so it can't be moved. The banks will now arrange its return. Please file a police report (GD) if you haven't yet, and never share your PIN or code.",
        "bn": "আপনার চুরি যাওয়া {stolen} টাকা আমরা খুঁজে পেয়েছি এবং পুরোটাই ফ্রিজ করেছি, তাই কেউ আর সরাতে পারবে না। টাকা ফেরতের কাজ এখন ব্যাংক করবে। GD না করে থাকলে করে নিন, আর PIN বা কোড কাউকে দেবেন না।",
        "banglish": "Apnar churi jawa {stolen} Tk amra khuje peyechi ebong purotai freeze korechi, tai keu ar shorate parbe na. Taka ferot er kaj ekhon bank korbe. GD na kore thakle kore nin, ar PIN ba code kauke deben na.",
    },
    "partial": {
        "en": "We froze {frozen} Tk of your stolen {stolen} Tk. We couldn't secure the rest. Please file a police report (GD) tonight and give it to your bank, which will take the next steps.",
        "bn": "আপনার চুরি যাওয়া {stolen} টাকার মধ্যে {frozen} টাকা আমরা ফ্রিজ করতে পেরেছি। বাকি টাকা আটকাতে পারিনি। আজ রাতেই GD করে ব্যাংকে জমা দিন। পরের কাজ ব্যাংক করবে।",
        "banglish": "Apnar churi jawa {stolen} Tk er moddhe {frozen} Tk amra freeze korte perechi. Baki taka atkate parini. Aj ratei GD kore bank e joma din. Porer kaj bank korbe.",
    },
    "lost": {
        "en": "We traced your stolen {stolen} Tk, but we couldn't secure it. We're sorry. Please file a police report (GD) tonight and give it to your bank. Our record of where the money went is ready for the bank.",
        "bn": "আপনার চুরি যাওয়া {stolen} টাকা আমরা খুঁজেছি, কিন্তু আটকাতে পারিনি। আমরা দুঃখিত। আজ রাতেই GD করে ব্যাংকে জমা দিন। টাকা কোথায় গেছে তার রেকর্ড ব্যাংকের জন্য তৈরি আছে।",
        "banglish": "Apnar churi jawa {stolen} Tk amra khujechi, kintu atkate parini. Amra dukkhito. Aj ratei GD kore bank e joma din. Taka kothay geche tar record bank er jonno toiri ache.",
    },
    "rejected": {
        "en": "We checked the payment you told us about. The bank records don't show enough to call it a theft, so we haven't frozen anyone's money. If you have more proof, such as a police report, please send it to your bank.",
        "bn": "আপনি যে লেনদেনের কথা বলেছেন, আমরা তা যাচাই করেছি। ব্যাংকের রেকর্ডে এটিকে চুরি বলার মতো যথেষ্ট প্রমাণ নেই, তাই কারও টাকা ফ্রিজ করিনি। GD-এর মতো আরও প্রমাণ থাকলে ব্যাংকে জমা দিন।",
        "banglish": "Apni je lenden er kotha bolechen, amra ta jachai korechi. Bank er record e etake churi bolar moto jothesto proman nei, tai karo taka freeze korini. GD er moto aro proman thakle bank e joma din.",
    },
    "unproven": {
        "en": "We took your report seriously and followed the payment, but the bank records don't yet prove that the receiver took part in a theft, so we haven't frozen their money. Your bank has our full record. Please file a police report (GD) tonight and give it to your bank.",
        "bn": "আপনার অভিযোগ আমরা গুরুত্ব দিয়ে দেখেছি এবং টাকাটির খোঁজ নিয়েছি। কিন্তু প্রাপক চুরিতে জড়িত কি না, ব্যাংকের রেকর্ডে তা এখনও প্রমাণ হয়নি, তাই তাঁর টাকা ফ্রিজ করিনি। আমাদের পুরো রেকর্ড আপনার ব্যাংকের কাছে আছে। আজ রাতেই GD করে ব্যাংকে জমা দিন।",
        "banglish": "Apnar ovijog amra gurutto diye dekhechi ebong taka tar khoj niyechi. Kintu prapok churi te jorito kina, bank er record e ta ekhono proman hoyni, tai tar taka freeze korini. Amader puro record apnar bank er kache ache. Aj ratei GD kore bank e joma din.",
    },
    "not_found": {
        "en": "We couldn't find the payment with the details we have, so nothing has been frozen. Please send your bank the transaction id (it starts with TX-) from your SMS or app, and we'll look again.",
        "bn": "যে তথ্য পেয়েছি তা দিয়ে লেনদেনটি খুঁজে পাইনি, তাই কিছু ফ্রিজ করা হয়নি। SMS বা অ্যাপ থেকে লেনদেনের আইডি (TX- দিয়ে শুরু) ব্যাংকে পাঠান, আমরা আবার দেখব।",
        "banglish": "Je tottho peyechi ta diye lenden ta khuje paini, tai kichu freeze kora hoyni. SMS ba app theke transaction id (TX- diye shuru) bank e pathan, amra abar dekhbo.",
    },
    "other_owner": {
        "en": "Thank you. We received your report and have looked into it. For privacy, we can only discuss the result with the account's owner. Please ask them to contact their bank and file a police report (GD).",
        "bn": "ধন্যবাদ। আপনার অভিযোগ আমরা পেয়েছি এবং খতিয়ে দেখেছি। গোপনীয়তার কারণে ফলাফল শুধু অ্যাকাউন্টের মালিককেই জানাতে পারি। তাঁকে নিজের ব্যাংকে যোগাযোগ করতে এবং GD করতে বলুন।",
        "banglish": "Dhonnobad. Apnar report amra peyechi ebong khotiye dekhechi. Privacy r karone folafol shudhu account er malik kei janate pari. Take nijer bank e jogajog korte ebong GD korte bolun.",
    },
    "duplicate": {
        "en": "This theft is already being handled in another report, so nothing is delayed. You don't need to write again.",
        "bn": "এই চুরির বিষয়টি আরেকটি অভিযোগে ইতিমধ্যে দেখা হচ্ছে, তাই কোনো দেরি হবে না। আবার লেখার দরকার নেই।",
        "banglish": "Ei churir bishoy ta arekta report e already dekha hocche, tai kono deri hobe na. Abar lekhar dorkar nei.",
    },
    "released": {
        "en": "We checked your account again and lifted the freeze on {frozen} Tk. You can use the money now. We're sorry for the trouble this caused.",
        "bn": "আমরা আপনার অ্যাকাউন্ট আবার যাচাই করে {frozen} টাকার ফ্রিজ তুলে নিয়েছি। এখন টাকা ব্যবহার করতে পারবেন। অসুবিধার জন্য আমরা দুঃখিত।",
        "banglish": "Amra apnar account abar jachai kore {frozen} Tk er freeze tule niyechi. Ekhon taka babohar korte parben. Oshubidhar jonno amra dukkhito.",
    },
    "release_refused": {
        "en": "We checked your request, but what we were told and the bank records don't support lifting the freeze, so it stays for now. You can take papers that show where the money came from to your bank.",
        "bn": "আপনার অনুরোধ আমরা যাচাই করেছি। কিন্তু দেওয়া তথ্য ও ব্যাংকের রেকর্ড ফ্রিজ তোলার পক্ষে যথেষ্ট নয়, তাই আপাতত ফ্রিজ থাকছে। টাকা কোথা থেকে এসেছে তার কাগজ নিয়ে ব্যাংকে যেতে পারেন।",
        "banglish": "Apnar onurodh amra jachai korechi. Kintu deya tottho o bank er record freeze tolar pokkhe jothesto noy, tai apatoto freeze thakche. Taka kotha theke esheche tar kagoj niye bank e jete paren.",
    },
    "no_freeze": {
        "en": "We checked your own accounts at the connected banks and found no fraud freeze on them. If a payment still fails, please contact your bank.",
        "bn": "সংযুক্ত ব্যাংকগুলোতে আপনার নিজের অ্যাকাউন্টে আমরা কোনো ফ্রড ফ্রিজ পাইনি। তারপরও লেনদেন না হলে আপনার ব্যাংকে যোগাযোগ করুন।",
        "banglish": "Connected bank gulote apnar nijer account e amra kono fraud freeze paini. Tarporo lenden na hole apnar bank e jogajog korun.",
    },
    "dispute": {
        "en": "This sounds like a problem with a purchase, not a theft, so we can't freeze the seller's money. Please talk to the seller first. If that fails, you can make a complaint through your bank.",
        "bn": "এটি কেনাকাটার সমস্যা বলে মনে হচ্ছে, চুরি নয়। তাই বিক্রেতার টাকা ফ্রিজ করা যাবে না। আগে বিক্রেতার সঙ্গে কথা বলুন। সমাধান না হলে ব্যাংকের মাধ্যমে অভিযোগ করতে পারেন।",
        "banglish": "Eta kenakatar shomossha mone hocche, churi noy. Tai bikretar taka freeze kora jabe na. Age bikretar sathe kotha bolun. Shomadhan na hole bank er maddhome ovijog korte paren.",
    },
    "private": {
        "en": "For privacy, we can't share anything about another person's account. The owner can ask their own bank.",
        "bn": "গোপনীয়তার কারণে অন্য কারও অ্যাকাউন্টের কোনো তথ্য আমরা দিতে পারি না। মালিক নিজে তাঁর ব্যাংকে জিজ্ঞেস করতে পারেন।",
        "banglish": "Privacy r karone onno karo account er kono tottho amra dite pari na. Malik nije tar bank e jiggesh korte paren.",
    },
    "spam": {
        "en": "Thank you for writing to us. If you ever need help with your account, write to us at any time.",
        "bn": "আমাদের লেখার জন্য ধন্যবাদ। অ্যাকাউন্ট নিয়ে কোনো সাহায্য লাগলে যেকোনো সময় লিখুন।",
        "banglish": "Amader lekhar jonno dhonnobad. Account niye kono shahajjo lagle jekono shomoy likhun.",
    },
}


def say(name: str, language: str, **amounts: int) -> str:
    return TEXTS[name].get(language, TEXTS[name]["en"]).format(**{k: f"{v:,}" for k, v in amounts.items()})
