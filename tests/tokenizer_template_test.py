from tokenizers import Tokenizer

tokenizer = Tokenizer.from_file("tokenizer.json")

print("Has apply_chat_template:",
      hasattr(tokenizer, "apply_chat_template"))

print("Available methods:")
print([
    method for method in dir(tokenizer)
    if "template" in method.lower()
])