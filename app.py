from flask import Flask, request, jsonify
from azure.data.tables import TableServiceClient
from datetime import datetime
import uuid

app = Flask(__name__)

# Directly embed the connection string (⚠️ sensitive, for testing only)
connection_string = (
    "DefaultEndpointsProtocol=https;"
    "AccountName=assuredatastore;"
    "AccountKey=BX+KQ19AVXtifW7n/lnhsxbzET2cpEgL4cZHlk7r7xGO3oXtciQPsvxsBSmF6kYfooNJfx3FMKa4+AStdIms2w==;"
    "EndpointSuffix=core.windows.net"
)

# Connect to Azure Table Storage
table_service = TableServiceClient.from_connection_string(connection_string)
table_client = table_service.get_table_client(table_name="tokenvault")  # ensure table exists

@app.route('/tokenize', methods=['POST'])
def tokenize():
    try:
        body = request.get_json(force=True)
        rows = body.get("data")
        if not isinstance(rows, list) or not all(isinstance(row, list) and len(row) == 1 for row in rows):
            return jsonify({"error": "Expected Snowflake-style row array: [[value]]"}), 400

        cc_numbers = [row[0] for row in rows]
        response = []

        # Step 1: Check existing tokens
        existing_tokens = {}
        for cc in cc_numbers:
            try:
                entity = table_client.get_entity(partition_key="CC", row_key=cc)
                existing_tokens[cc] = entity["token"]
            except Exception:
                pass  # Not found

        # Step 2: Create new tokens for missing entries
        for cc in cc_numbers:
            if cc in existing_tokens:
                response.append([existing_tokens[cc]])
            else:
                new_token = "tok_" + str(uuid.uuid4()).replace("-", "")
                table_client.create_entity({
                    "PartitionKey": "CC",
                    "RowKey": cc,
                    "token": new_token,
                    "original": cc,
                    "created_at": datetime.utcnow().isoformat()
                })
                response.append([new_token])

        return jsonify({"data": response}), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/detokenize', methods=['POST'])
def detokenize():
    try:
        body = request.get_json(force=True)
        rows = body.get("data")
        if not isinstance(rows, list) or not all(isinstance(row, list) and len(row) == 1 for row in rows):
            return jsonify({"error": "Expected Snowflake-style row array: [[value]]"}), 400

        tokens = [row[0] for row in rows]
        response = []

        for token in tokens:
            entities = table_client.list_entities(query_filter=f"token eq '{token}'")
            found = False
            for entity in entities:
                response.append([entity["original"]])
                found = True
                break
            if not found:
                response.append([None])

        return jsonify({"data": response}), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
