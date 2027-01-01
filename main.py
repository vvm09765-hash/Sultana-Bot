
@bot.event
async def on_message(message):

    if message.author.bot:
        return

    if bot.user not in message.mentions:
        return

    content = re.sub(
        rf"<@!?{bot.user.id}>",
        "",
        message.content
    ).strip()

    prompt = f"""
أنت سلطانة في دردشة ديسكورد.

العضو قال: {content if content else "عملك منشن بدون كلام"}

ردي عليه بشكل طبيعي وعفوي.

قواعدك:
- لو منشن بدون كلام: ابدأي بمعنى عايز إيه يا هباب.
- لو قال هلا: ردي بكلمة بهلا ضمن جملة طبيعية.
- لو بعت نقطة: اسخري منه بمعنى بتميز نفسك بنقطة؟
- لو سأل سؤال: جاوبي إجابة صحيحة ومفيدة زي ChatGPT.
- غيري صياغة الرد كل مرة.
- ممنوع تكرار نفس الجمل المحفوظة.
- خليكي ساخرة وذكية ومغرورة.
- اتكلمي مصري مع شوية خليجي.
- كل رد لا يقل عن 10 كلمات.
- متستخدميش كلام ترحيب طويل.
- متشرحيش شخصيتك.

"""

    async with message.channel.typing():
        answer = await ask_sultana(prompt)

    await message.reply(answer[:1900])
