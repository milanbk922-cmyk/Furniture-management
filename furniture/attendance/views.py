from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from datetime import date
from django.utils.dateparse import parse_date
from django.utils import timezone
from django.core.exceptions import ValidationError
from django.db import transaction
from django.views.decorators.http import require_POST
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from django.db.models import Count, Q, Sum, Exists, OuterRef

from employees.models import Employee
from .models import MonthlySalary
from .services import calculate_employee_salary

from .models import Employee, Attendance, EmployeeMoneyTaken

from django.contrib.auth.decorators import login_required
# Create your views here.
@login_required
def attendance(request):
    selected_date = request.GET.get('date')
    if selected_date:
        selected_date = parse_date(selected_date)
    if not selected_date:
        from django.utils import timezone
        selected_date = timezone.localdate()
    employees = Employee.objects.filter(status=True)
    attendance_records = Attendance.objects.filter(
        date= selected_date
    )
    attendance_map = {
        record.employee_id : record.status
        for record in attendance_records
    }

    # Fetch money transactions for selected date
    money_records = EmployeeMoneyTaken.objects.filter(
        date=selected_date
    ).select_related('employee').order_by('created_at')

    money_map = {}

    for record in money_records:
        money_map.setdefault(record.employee_id, []).append(record)

    employee_data = []

    for employee in employees:
        transactions = money_map.get(employee.id, [])

        total_taken = sum(
            (item.amount for item in transactions),
            Decimal('0.00')
        )
        employee_data.append(
            {
                'employee':employee,
                'status':attendance_map.get(
                    employee.id, 10
                ),
                'money_transactions': transactions,
                'total_taken':total_taken,
            })
    
    return render(request, 'attendances/attendance.html',{
        'employee_data':employee_data,
        'selected_date':selected_date,
    })

@login_required
@require_POST
def save_attendance(request):
    selected_date = parse_date(request.POST.get('date'))
    if not selected_date:
        return redirect(attendance)
    with transaction.atomic():
        for employee in Employee.objects.filter(status=True):
            status = request.POST.get(
                f'attendance_{employee.id}'
            )
            if status in [
                '0','1','2','3','4',
                '5','6','7','8','9','10'
                ]:
                Attendance.objects.update_or_create(
                    employee=employee,
                    date=selected_date,
                    defaults={'status':int(status)}
                )
    return redirect(f'/sidebar/attendance/?date={selected_date}')

@login_required
@require_POST
def save_employee_money(request):
    selected_date = parse_date(request.POST.get('date', ''))
    employee_id = request.POST.get('employee_id')
    amount = request.POST.get('amount', '').strip()
    reason = request.POST.get('reason', '').strip()

    if not selected_date:
        return redirect(attendance)

    employee = get_object_or_404(
        Employee,
        id=employee_id,
        status=True
    )

    try:
        amount = Decimal(amount)
    except (InvalidOperation, TypeError):
        return redirect(f'/sidebar/attendance/?date={selected_date}')

    if amount <= 0:
        return redirect(f'/sidebar/attendance/?date={selected_date}')

    EmployeeMoneyTaken.objects.create(
        employee=employee,
        date=selected_date,
        amount=amount,
        reason=reason
    )

    return redirect(f'/sidebar/attendance/?date={selected_date}')

@login_required
def monthly_salary_list(request):
    today = timezone.localdate()

    # Salary records up to the current month
    due_salaries = MonthlySalary.objects.filter(
        Q(year__lt=today.year) |
        Q(year=today.year, month__lte=today.month)
    )

    # Find employees who have at least one salary record
    # and employees who still have an unpaid salary
    employees_with_salary = due_salaries.filter(
        employee_id=OuterRef("pk")
    )

    employees_with_pending = due_salaries.filter(
        employee_id=OuterRef("pk"),
        payment_status="pending",
        payable_amount__gt=0
    )

    # Count employees whose all recorded salaries are paid
    paid_employees = Employee.objects.filter(
        status=True
    ).annotate(
        has_salary=Exists(employees_with_salary),
        has_pending=Exists(employees_with_pending)
    ).filter(
        has_salary=True,
        has_pending=False
    ).count()

    # Count all pending salary payments
    pending_payments = due_salaries.filter(
        payment_status="pending",
        payable_amount__gt=0
    ).count()

    month = int(request.GET.get("month", today.month))
    year = int(request.GET.get("year", today.year))

    salary_records = MonthlySalary.objects.filter(
        month = month,
        year = year
    ).select_related("employee")

    # total unpaid salary across All months and years
    total_unpaid_salary = MonthlySalary.objects.filter(
        payment_status="pending"
    ).aggregate(
        total=Sum("payable_amount")
    )["total"] or Decimal("0.00")

    employees = Employee.objects.filter(status=True).annotate(
        has_salary=Exists(employees_with_salary),
        has_pending=Exists(employees_with_pending)
    )

    context = {
        "active_employees" : employees.count(),
        "salary_records":salary_records,
        "month":month,
        "year":year,
        "employees":employees,
        "total_unpaid_salary":total_unpaid_salary,
        "paid_employees": paid_employees,
        "pending_payments": pending_payments,
    }
    return render(request, 'attendances/monthlysalary.html', context)

@login_required
def salary_detail(request,pk):
    employee = get_object_or_404(Employee,pk=pk)
    today = timezone.localdate()
    try:
        month = int(request.GET.get("month",today.month))
        year = int(request.GET.get("year",today.year))
        date(year, month, 1)
    except(ValueError, TypeError):
        month = today.month
        year = today.year
    attendance_records = Attendance.objects.filter(
         employee=employee,
         date__year=year,
         date__month=month
     ).order_by("date")
    attendance_summary= attendance_records.aggregate(
        present=Count("id", filter=Q(status=10)),
        absent = Count("id", filter=Q(status=0)),
        partial=Count("id", filter=Q(status__gte=1, status__lte=9)),
    )
    advances = EmployeeMoneyTaken.objects.filter(
        employee=employee,
        date__year=year,
        date__month=month
    )
    # Total hours worked in the selected month
    total_hours = attendance_records.aggregate(
        total = Sum("status")
    )["total"] or 0

    #Employee's daily salary
    daily_salary = employee.salary
    # Calculate hourly rate
    hourly_rate = daily_salary / Decimal("10")
    # Calculate earned salary
    gross_salary=(
        hourly_rate * Decimal(total_hours)
    ).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP
    )
    # Calculate total advances
    advance_amount= advances.aggregate(
        total=Sum("amount")
    )["total"] or Decimal("0.00")
    # Calculate remaining payable salary
    payable_salary = (
        gross_salary - advance_amount
    ).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP
    )

    # Automatically create a Pending salary record if it doesn't exist
    salary_record, created = MonthlySalary.objects.get_or_create(
        employee=employee,
        month=month,
        year=year,
        defaults={
            "daily_salary": daily_salary,
            "recorded_days": attendance_records.count(),
            "total_hours": total_hours,
            "gross_salary": gross_salary,
            "advance_amount": advance_amount,
            "payable_amount": payable_salary,
            "payment_status": "pending",
        }
    )

    # Update salary details if the record is still pending
    if not created and salary_record.payment_status == "pending":
        salary_record.daily_salary = daily_salary
        salary_record.recorded_days = attendance_records.count()
        salary_record.total_hours = total_hours
        salary_record.gross_salary = gross_salary
        salary_record.advance_amount = advance_amount
        salary_record.payable_amount = payable_salary
        salary_record.save()
    
    # Handle payment submission
    if request.method =="POST" and request.POST.get("action") == "mark_paid":
        if salary_record and salary_record.payment_status =="paid":
            messages.info(request, "This salary has already been paid.")
        elif payable_salary < Decimal("0.00"):
            messages.error(
                request,
                "Payment cannot be complete because advances exceed earned salary."
            )
        else:
            with transaction.atomic():
                salary_record, created = MonthlySalary.objects.get_or_create(
                    employee=employee,
                    month=month,
                    year=year,
                    defaults={
                        "daily_salary": daily_salary,
                        "recorded_days": attendance_records.count(),
                        "total_hours": total_hours,
                        "gross_salary": gross_salary,
                        "advance_amount": advance_amount,
                        "payable_amount": payable_salary,
                        "payment_status": "pending",
                    }
                )
                # Refresh and check the record before making it paid
                salary_record=MonthlySalary.objects.select_for_update().get(
                    pk=salary_record.pk
                )
                if salary_record.payment_status == "paid":
                    messages.info(request, "This salary has already been paid.")
                else:
                    # save the final salary snapshot
                    salary_record.daily_salary = daily_salary
                    salary_record.recorded_days = attendance_records.count()
                    salary_record.total_hours = total_hours
                    salary_record.gross_salary = gross_salary
                    salary_record.advance_amount = advance_amount
                    salary_record.payable_amount = payable_salary

                    salary_record.payment_status = "paid"
                    salary_record.paid_at = timezone.now()

                    salary_record.save()
                    messages.success(
                        request,
                        f"Salary paid successfully to {employee.name}."
                    )
        return redirect(
            f"{request.path}?month={month}&year={year}"
        )
    # Display saved salary values for already-paid records
    if salary_record and salary_record.payment_status == "paid":

        daily_salary = salary_record.daily_salary
        total_hours = salary_record.total_hours
        gross_salary = salary_record.gross_salary
        advance_amount = salary_record.advance_amount
        payable_salary = salary_record.payable_amount
    context = {
        "employee": employee,
        "month":month,
        "year":year,
        "selected_date":date(year,month,1),
        "attendance_records":attendance_records,
        "advances":advances,
        "attendance_summary":attendance_summary,
        "daily_salary": daily_salary,
        "total_hours": total_hours,
        "hourly_rate": hourly_rate,
        "gross_salary": gross_salary,
        "advance_amount": advance_amount,
        "payable_salary": payable_salary,
        "salary_record": salary_record,
    }
    return render(request, 'attendances/salary_detail.html',context)
