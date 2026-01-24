from langchain_core.tools import tool
from deepagents_cli.config import create_model

# Define a simple test tool
@tool
def get_weather(city: str) -> str:
    """Get the current weather for a city.

    Args:
        city: The name of the city to get weather for

    Returns:
        A string describing the weather
    """
    # Mock weather data
    return f"The weather in {city} is sunny and 72°F"

@tool
def calculate(operation: str, a: float, b: float) -> float:
    """Perform a mathematical operation on two numbers.

    Args:
        operation: The operation to perform (add, subtract, multiply, divide)
        a: First number
        b: Second number

    Returns:
        The result of the operation
    """
    if operation == "add":
        return a + b
    elif operation == "subtract":
        return a - b
    elif operation == "multiply":
        return a * b
    elif operation == "divide":
        return a / b if b != 0 else float('inf')
    else:
        return 0.0

# Create model using the same approach as run_rlm.py
model = create_model()

# Bind tools to the model
model_with_tools = model.bind_tools([get_weather, calculate])

print("=" * 60)
print("Test 1: Simple question (no tool)")
print("=" * 60)
response = model.invoke([
    {
        "role": "user",
        "content": "What is the capital of France?"
    }
])
print(f"Response: {response.content}")
print()

print("=" * 60)
print("Test 2: Question requiring tool call")
print("=" * 60)
response = model_with_tools.invoke([
    {
        "role": "user",
        "content": "What's the weather like in Paris?"
    }
])
print(f"Response content: {response.content}")
print(f"Tool calls: {response.tool_calls if hasattr(response, 'tool_calls') else 'None'}")
print()

print("=" * 60)
print("Test 3: Math calculation")
print("=" * 60)
response = model_with_tools.invoke([
    {
        "role": "user",
        "content": "What is 123 multiplied by 456?"
    }
])
print(f"Response content: {response.content}")
print(f"Tool calls: {response.tool_calls if hasattr(response, 'tool_calls') else 'None'}")
