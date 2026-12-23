from groq import (
    APIConnectionError,
    APITimeoutError,
    APIStatusError
)


def run_with_fallback(operation, models):
    last_error = None

    for model in models:
        try:
            print(f"Trying model: {model}")

            result = operation(model)

            print(f"Successful model: {model}")

            return result

        except (APIConnectionError, APITimeoutError) as error:
            last_error = error
            print(f"Connection failed: {model}")

        except APIStatusError as error:
            if error.status_code in (404, 408, 429) or (
                error.status_code >= 500
            ):
                last_error = error
                print(f"Model unavailable: {model}")
            else:
                raise

    raise RuntimeError(
        "All configured models failed."
    ) from last_error
