from tokenizers import Tokenizer

TOKENIZER_PATH = "tokenizer.json"

tokenizer = Tokenizer.from_file(TOKENIZER_PATH)

text = "Привет! Какая погода сегодня в Москве?"

encoding = tokenizer.encode(text)

decoded = tokenizer.decode(encoding.ids)

print("Decoded:", decoded)
print("Roundtrip successful:", decoded == text)

print("Text:", text)
print("Tokens:", encoding.tokens)
print("Token IDs:", encoding.ids)
print("Token count:", len(encoding.ids))