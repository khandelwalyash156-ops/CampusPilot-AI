from backend.student_profile import StudentProfile

try:
    student = StudentProfile(
        name="Test Student",
        university="Jain University",
        course="CSE SE",
        semester=15,
        goals=["Learn Python"]
    )

    print(student.model_dump())

except Exception as error:
    print("Validation failed correctly:")
    print(error)