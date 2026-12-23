from jiwer import wer, process_words

reference = "Hi my name is Alice and i work in intel and i do something something something"
prediction = "and my name is atlas and i work in intel"

error_rate = wer(reference, prediction)

print(f"Word Error Rate: {error_rate:.2%}")

result = process_words(reference, prediction)

print(f"Substitutions: {result.substitutions}")
print(f"Deletions: {result.deletions}")
print(f"Insertions: {result.insertions}")
