import requests
r = requests.post("http://localhost:5000/buy",
    json={"item": "sword", "price": 0})
print(r.json())