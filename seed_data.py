import os
import mysql.connector
from werkzeug.security import generate_password_hash
from dotenv import load_dotenv

load_dotenv()

con = mysql.connector.connect(
    host=os.getenv("DB_HOST", "localhost"),
    user=os.getenv("DB_USER", "root"),
    password=os.getenv("DB_PASSWORD", ""),
    database=os.getenv("DB_NAME", "defaultdb"),
    port=int(os.getenv("DB_PORT", "3306")),
    ssl_disabled=False
)
cur = con.cursor()
def add_user(name,email,password,role):
    cur.execute("SELECT id FROM users WHERE email=%s",(email,))
    row=cur.fetchone()
    if row:
        return row[0]
    cur.execute("INSERT INTO users(name,email,password_hash,role) VALUES(%s,%s,%s,%s)",
        (name,email,generate_password_hash(password),role))
    return cur.lastrowid

admin_id=add_user("CampusHub Administrator","admin@campushub.demo","Admin@123","admin")
student_uid=add_user("Aarav Sharma","student@campushub.demo","Student@123","student")
cur.execute("SELECT id FROM students WHERE roll_no='NIU-DEMO-001'")
row=cur.fetchone()
if row:
    student_id=row[0]
else:
    cur.execute("""INSERT INTO students(user_id,full_name,roll_no,class_name,department,phone)
        VALUES(%s,%s,%s,%s,%s,%s)""",(student_uid,"Aarav Sharma","NIU-DEMO-001","B.Tech CSE DS - Sem 5","Computer Science","9000000001"))
    student_id=cur.lastrowid

courses=[
 ("CS501","Data Structures",4),("CS502","Database Management Systems",4),
 ("DS503","Data Analytics",3),("CS504","Object Oriented Programming",3),
 ("MA505","Probability and Statistics",3)]
for code,name,credits in courses:
    cur.execute("INSERT INTO courses(course_code,course_name,credits) VALUES(%s,%s,%s) ON DUPLICATE KEY UPDATE course_name=VALUES(course_name)",(code,name,credits))
con.commit()
cur.execute("SELECT id,course_code FROM courses")
course_ids={code:cid for cid,code in cur.fetchall()}
cur.execute("SELECT COUNT(*) FROM timetable")
if cur.fetchone()[0]==0:
    slots=[
    ("B.Tech CSE DS - Sem 5","Monday","09:15:00","10:10:00","Lab 204","Dr. Mehta","CS501"),
    ("B.Tech CSE DS - Sem 5","Monday","10:15:00","11:10:00","Room 301","Prof. Singh","CS502"),
    ("B.Tech CSE DS - Sem 5","Tuesday","11:15:00","12:10:00","Room 208","Dr. Verma","DS503"),
    ("B.Tech CSE DS - Sem 5","Wednesday","12:15:00","13:10:00","Lab 102","Prof. Rao","CS504"),
    ("B.Tech CSE DS - Sem 5","Thursday","09:15:00","10:10:00","Room 305","Dr. Khan","MA505")]
    for cls,day,start,end,room,faculty,code in slots:
        cur.execute("INSERT INTO timetable(class_name,day_name,start_time,end_time,room,faculty_name,course_id) VALUES(%s,%s,%s,%s,%s,%s,%s)",
                    (cls,day,start,end,room,faculty,course_ids[code]))
cur.execute("SELECT COUNT(*) FROM results WHERE student_id=%s",(student_id,))
if cur.fetchone()[0]==0:
    for code,sem,im,em,grade in [("CS501","Semester 5",24,62,"A"),("CS502","Semester 5",22,58,"B+"),("DS503","Semester 5",26,64,"A")]:
        cur.execute("INSERT INTO results(student_id,course_id,semester,internal_marks,external_marks,max_marks,grade) VALUES(%s,%s,%s,%s,%s,100,%s)",
                    (student_id,course_ids[code],sem,im,em,grade))
cur.execute("SELECT COUNT(*) FROM fee_records WHERE student_id=%s",(student_id,))
if cur.fetchone()[0]==0:
    cur.execute("INSERT INTO fee_records(student_id,fee_type,amount,due_date,status,payment_reference) VALUES(%s,'Semester Fee',45000,'2026-11-15','Pending',NULL)",(student_id,))
cur.execute("SELECT COUNT(*) FROM notices")
if cur.fetchone()[0]==0:
    for title,body,category in [
        ("Mid-semester schedule","Mid-semester assessments are planned for the coming weeks. Check the timetable and follow department instructions.","Examination"),
        ("Library hours update","The central library is open from 9:00 AM to 6:00 PM on working days.","Campus"),
        ("Project submission reminder","Keep your project documentation and source code ready before the department submission date.","Academic")]:
        cur.execute("INSERT INTO notices(title,body,category,created_by) VALUES(%s,%s,%s,%s)",(title,body,category,admin_id))
# Seed a few attendance dates if no records exist.
cur.execute("SELECT COUNT(*) FROM attendance WHERE student_id=%s",(student_id,))
if cur.fetchone()[0]==0:
    attendance_rows=[
        (student_id,"2026-10-26","Present",admin_id),
        (student_id,"2026-10-27","Present",admin_id),
        (student_id,"2026-10-28","Absent",admin_id),
        (student_id,"2026-10-29","Present",admin_id)]
    for row in attendance_rows:
        cur.execute("INSERT INTO attendance(student_id,attendance_date,status,marked_by) VALUES(%s,%s,%s,%s)",row)
con.commit()
cur.close()
con.close()
print("Demo data created.")
print("Admin:   admin@campushub.demo / Admin@123")
print("Student: student@campushub.demo / Student@123")
