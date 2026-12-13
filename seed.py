from app import query, generate_password_hash

rooms = [("101", 3), ("102", 3), ("103", 2), ("104", 2), ("105", 4)]
# name, roll, phone, room, fee status, complaint
students = [
    ("Aditi Sharma", "CS001", "9000000001", "101", "Paid", "Fan is not working"),
    ("Riya Verma", "CS002", "9000000002", "101", "Pending", None),
    ("Sneha Jain", "CS003", "9000000003", "101", "Paid", None),
    ("Pooja Patel", "CS004", "9000000004", "102", "Paid", "Water leakage in bathroom"),
    ("Neha Gupta", "CS005", "9000000005", "102", "Pending", None),
    ("Kavya Singh", "CS006", "9000000006", "103", "Paid", None),
    ("Isha Mehta", "CS007", "9000000007", "103", "Pending", "Wi-Fi is very slow"),
    ("Tanya Joshi", "CS008", "9000000008", "104", "Paid", None),
    ("Muskan Khan", "CS009", "9000000009", "105", "Pending", None),
    ("Priya Yadav", "CS010", "9000000010", "105", "Paid", "Room light is broken"),
]

for number, beds in rooms:
    if not query("SELECT id FROM rooms WHERE number=%s", (number,), one=True):
        query("INSERT INTO rooms(number,capacity) VALUES(%s,%s)", (number, beds))

for name, roll, phone, room, status, complaint in students:
    if query("SELECT id FROM users WHERE username=%s", (roll,), one=True):
        continue  # already added
    uid = query("INSERT INTO users(username,password,role) VALUES(%s,%s,'student')",
                (roll, generate_password_hash("student123")))
    rid = query("SELECT id FROM rooms WHERE number=%s", (room,), one=True)["id"]
    sid = query("INSERT INTO students(user_id,name,roll,phone,room_id) VALUES(%s,%s,%s,%s,%s)",
                (uid, name, roll, phone, rid))
    query("INSERT INTO fees(student_id,month,amount,status) VALUES(%s,'December 2026',5000,%s)", (sid, status))
    if complaint:
        query("INSERT INTO complaints(student_id,message) VALUES(%s,%s)", (sid, complaint))

print("Sample data added.")
