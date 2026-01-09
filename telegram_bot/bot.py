import logging
import asyncio
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from io import BytesIO
import openai
from PIL import Image
import os

# Enable logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# In-memory storage for conversation history (in production, use a database)
conversation_history = {}

# Initialize OpenAI client
openai_client = None

def initialize_openai():
    global openai_client
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        logger.error("OPENAI_API_KEY environment variable not set!")
        return False
    openai_client = openai.AsyncOpenAI(api_key=api_key)
    return True

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Send a message when the command /start is issued."""
    user_id = update.effective_user.id
    conversation_history[user_id] = []
    
    welcome_message = (
        "👋 Привет! Я AI-ассистент в Telegram.\n\n"
        "Я могу:\n"
        "• Поддерживать контекст разговора 🗨️\n"
        "• Отвечать на вопросы 🤔\n"
        "• Генерировать изображения по запросу 🖼️\n\n"
        "Попробуйте попросить меня что-нибудь нарисовать!"
    )
    await update.message.reply_text(welcome_message)

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle incoming messages."""
    user_id = update.effective_user.id
    user_message = update.message.text
    
    # Initialize conversation history for this user if not exists
    if user_id not in conversation_history:
        conversation_history[user_id] = []
    
    # Add user message to history
    conversation_history[user_id].append({"role": "user", "content": user_message})
    
    # Check if user requested an image
    image_keywords = ["photo", "image", "picture", "draw", "нарисуй", "картинку", "изображение", "фото", "рисунок", "арт", "арт-работу"]
    is_image_request = any(keyword in user_message.lower() for keyword in image_keywords)
    
    if is_image_request:
        # Generate image description from AI
        try:
            # Create a temporary copy of the conversation for image description
            temp_history = conversation_history[user_id].copy()
            temp_history.append({
                "role": "system", 
                "content": "Describe the image the user wants in a detailed prompt for an image generation model. Be specific about style, colors, composition, and any important details."
            })
            
            image_response = await openai_client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=temp_history,
                max_tokens=100
            )
            
            image_description = image_response.choices[0].message.content.strip()
            
            # Generate the image
            image_response = await openai_client.images.generate(
                prompt=image_description,
                n=1,
                size="512x512"
            )
            
            # Get image URL
            image_url = image_response.data[0].url
            
            # Send the image
            await update.message.reply_photo(photo=image_url, caption=f"🎨 Вот что я нарисовал для вас:\n\n{image_description}")
            
            # Add to conversation history
            conversation_history[user_id].append({
                "role": "assistant", 
                "content": f"Generated image: {image_description}"
            })
            
        except Exception as e:
            logger.error(f"Error generating image: {e}")
            error_message = "😔 Извините, не удалось сгенерировать изображение. Попробуйте переформулировать запрос."
            await update.message.reply_text(error_message)
            conversation_history[user_id].append({"role": "assistant", "content": error_message})
    
    else:
        # Handle regular conversation
        try:
            # Prepare messages for OpenAI, including conversation history
            messages = [
                {"role": "system", "content": "You are an AI assistant integrated into a Telegram bot. Maintain contextual conversations without breaking character, keep track of conversation history, respond naturally and helpfully to user queries, and use emojis and casual tone appropriate for Telegram messaging."}
            ]
            messages.extend(conversation_history[user_id])
            
            response = await openai_client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=messages,
                max_tokens=500
            )
            
            ai_response = response.choices[0].message.content
            
            # Add AI response to conversation history
            conversation_history[user_id].append({"role": "assistant", "content": ai_response})
            
            # Send response to user
            await update.message.reply_text(ai_response)
            
        except Exception as e:
            logger.error(f"Error processing message: {e}")
            error_message = "😔 Извините, произошла ошибка при обработке вашего сообщения. Попробуйте снова."
            await update.message.reply_text(error_message)
            conversation_history[user_id].append({"role": "assistant", "content": error_message})

def main():
    """Start the bot."""
    # Initialize OpenAI
    if not initialize_openai():
        logger.error("Failed to initialize OpenAI client. Exiting...")
        return
    
    # Create the Application and pass it your bot's token
    application = Application.builder().token(os.getenv("TELEGRAM_BOT_TOKEN")).build()

    # Register handlers
    application.add_handler(CommandHandler("start", start))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    # Run the bot until the user presses Ctrl-C
    application.run_polling()

if __name__ == '__main__':
    main()