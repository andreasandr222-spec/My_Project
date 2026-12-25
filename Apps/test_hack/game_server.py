from flask import Flask, request, jsonify
app = Flask(__name__)

state = {"coins": 0, "owned": []}          # η "αλήθεια" ζει εδώ
PRICES = {"sword": 50, "shield": 30, "potion": 10}

@app.route("/state")
def get_state():
    return jsonify(state)

@app.route("/click", methods=["POST"])
def click():
    state["coins"] += 5
    return jsonify(state)

@app.route("/buy", methods=["POST"])
def buy():
    data = request.get_json()
    item = data["item"]
    price = data["price"]          # ⚠️ ΤΟ ΜΟΝΟ ΚΕΝΟ: πιστεύει τον παίκτη

    if item not in PRICES:                  # σωστός έλεγχος
        return jsonify({"error": "άγνωστο αντικείμενο"}), 400
    if state["coins"] < price:              # σωστός έλεγχος
        return jsonify({"error": "λίγα νομίσματα"}), 400

    state["coins"] -= price
    state["owned"].append(item)
    return jsonify(state)

app.run(port=5000)