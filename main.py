
@bot.event
async def on_message(message):
    if message.author.bot:
        return

    command = message.content.strip().lower()

    # تشغيل وضع التحكم
    if command == "!انا":
        if message.author.id != OWNER_ID:
            return

        impersonation_channels.add(message.channel.id)
        try:
            await message.delete()
        except discord.HTTPException:
            pass

        await message.channel.send("تم تفعيل وضع التحكم.")
        return

    # إيقاف وضع التحكم
    if command == "!رجوع":
        if message.author.id != OWNER_ID:
            return

        impersonation_channels.discard(message.channel.id)

        try:
            await message.delete()
        except discord.HTTPException:
            pass

        await message.channel.send("رجعت تيامات لطبيعتها.")
        return

    impersonating = message.channel.id in impersonation_channels

    # في وضع التحكم: انشر رسائلك باسم البوت واحذف رسالتك الأصلية
    if impersonating and message.author.id == OWNER_ID:
        text = message.content

        if not text and not message.attachments:
            return

        try:
            await message.delete()
        except discord.Forbidden:
            await message.channel.send("محتاج صلاحية إدارة الرسائل عشان أخفي رسالتك.")
            return
        except discord.HTTPException:
            return

        try:
            if text:
                await message.channel.send(
                    text[:2000],
                    allowed_mentions=discord.AllowedMentions.none()
                )

            for attachment in message.attachments:
                await message.channel.send(
                    attachment.url,
                    allowed_mentions=discord.AllowedMentions.none()
                )

        except discord.HTTPException as error:
            print(f"Impersonation send error: {error}")

        return

    # باقي نظام البوت الطبيعي
    has_img = has_image_attachment(message)

    user_stats = record_activity(
        message.author.id,
        xp_gain=15,
        has_image=has_img,
    )

    if message.guild and has_img and user_stats["level"] < IMAGE_MIN_LEVEL:
        try:
            await message.delete()
            await message.channel.send(
                f"{message.author.mention} الصور مو قبل لفل {IMAGE_MIN_LEVEL}، شد حيلك شوية."
            )
        except discord.HTTPException:
            pass
        return

    if isinstance(message.author, discord.Member):
        await sync_streak_nickname(
            message.author,
            user_stats["streak"],
            bool(user_stats.get("streak_changed", False)),
        )

    own_role = message.guild.self_role if message.guild else None
    replied_msg = await get_replied_message(message)

    is_reply_to_me = (
        replied_msg is not None
        and replied_msg.author.id == bot.user.id
    )

    called = (
        bot.user in message.mentions
        or (own_role is not None and own_role in message.role_mentions)
        or NAME.search(message.content) is not None
        or is_reply_to_me
    )

    if not called:
        return

    question = re.sub(rf"<@!?{bot.user.id}>", "", message.content)

    if own_role:
        question = question.replace(own_role.mention, "")

    question = question.strip() or "(منشن بدون كلام)"

    if replied_msg and replied_msg.content:
        prompt_text = (
            f"[رد على رسالة سابقة من {replied_msg.author.display_name}: "
            f"\"{replied_msg.content.strip()[:250]}\"]\n"
            f"{message.author.display_name}: {question}"
        )
    else:
        prompt_text = f"{message.author.display_name}: {question}"

    try:
        async with message.channel.typing():
            answer = await ask_ai(
                message.channel.id,
                message.guild,
                prompt_text,
                user_stats=user_stats,
                impersonating=False,
            )

        await message.reply(answer[:1900])

    except Exception as error:
        print(f"Error: {type(error).__name__}: {error}")
        try:
            await message.reply("صارت عندي مشكلة، ارجع احچي وياي بعد شوية")
        except discord.HTTPException:
            pass
        return

    if message.guild and random.random() < 0.25:
        stickers = [s for s in message.guild.stickers if s.available]
        if stickers:
            try:
                await message.channel.send(stickers=[random.choice(stickers)])
            except discord.HTTPException:
                pass
