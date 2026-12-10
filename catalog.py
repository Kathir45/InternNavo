PROGRAMS = [
 {'id':'web','title':'Web Development','icon':'</>','tag':'Development','description':'Build responsive, interactive websites and ship practical web projects.','skills':['HTML','CSS','JavaScript','Git'],'tasks':['Build a responsive landing page','Create a personal portfolio','Build a JavaScript calculator','Create an API-powered weather app','Build a full-stack task manager']},
 {'id':'python','title':'Python Programming','icon':'Py','tag':'Development','description':'Learn programming foundations through real automation and applications.','skills':['Python','Git','SQL'],'tasks':['Create a command-line calculator','Build a contact book','Automate file organization','Build a REST API client','Create a data analysis script']},
 {'id':'data','title':'Data Science','icon':'▥','tag':'Data & AI','description':'Explore data, visualize insights and communicate meaningful results.','skills':['Python','SQL','Pandas'],'tasks':['Clean a public dataset','Create exploratory visualizations','Write SQL analysis queries','Build a dashboard','Present a data insights report']},
 {'id':'ai','title':'AI & Machine Learning','icon':'✳','tag':'Data & AI','description':'Understand machine learning and build responsible AI prototypes.','skills':['Python','Pandas','Machine Learning'],'tasks':['Explore a dataset','Train a regression model','Evaluate a classifier','Build a recommendation prototype','Document an AI project']},
 {'id':'java','title':'Java Programming','icon':'Jv','tag':'Development','description':'Practice object-oriented programming and develop robust applications.','skills':['Java','Git','SQL'],'tasks':['Build a calculator','Create a student management CLI','Implement an OOP library system','Connect an application to SQL','Build and document a Java project']},
 {'id':'design','title':'UI/UX Design','icon':'◈','tag':'Design','description':'Research, prototype and design thoughtful digital experiences.','skills':['UI/UX','Figma'],'tasks':['Conduct a user research exercise','Design wireframes','Create a design system','Prototype a mobile application','Conduct a usability review']}
]
RESOURCES = {
 'HTML': [('HTML fundamentals','https://developer.mozilla.org/en-US/docs/Learn_web_development/Core/Structuring_content','Documentation'),('Responsive web design','https://www.freecodecamp.org/learn/2022/responsive-web-design/','Course')],
 'CSS': [('CSS fundamentals','https://developer.mozilla.org/en-US/docs/Learn_web_development/Core/Styling_basics','Documentation'),('Flexbox practice','https://flexboxfroggy.com/','Exercise')],
 'JavaScript': [('JavaScript guide','https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide','Documentation'),('JavaScript algorithms','https://www.freecodecamp.org/learn/javascript-algorithms-and-data-structures-v8/','Course')],
 'Git': [('Git book','https://git-scm.com/book/en/v2','Documentation'),('GitHub Skills','https://skills.github.com/','Course')],
 'Python': [('Python tutorial','https://docs.python.org/3/tutorial/','Documentation'),('Python course search','https://www.youtube.com/results?search_query=freecodecamp+python+beginner+course','Video search')],
 'SQL': [('SQL tutorial','https://www.postgresql.org/docs/current/tutorial-sql.html','Documentation'),('SQL practice','https://sqlbolt.com/','Exercise')],
 'Pandas': [('Pandas getting started','https://pandas.pydata.org/docs/getting_started/index.html','Documentation'),('Pandas learning','https://www.kaggle.com/learn/pandas','Course')],
 'Machine Learning': [('ML crash course','https://developers.google.com/machine-learning/crash-course','Course'),('Scikit-learn user guide','https://scikit-learn.org/stable/user_guide.html','Documentation')],
 'Java': [('Learn Java','https://dev.java/learn/','Documentation'),('Java course search','https://www.youtube.com/results?search_query=freecodecamp+java+course','Video search')],
 'UI/UX': [('Design principles','https://www.nngroup.com/articles/','Articles'),('Material Design','https://m3.material.io/','Documentation')],
 'Figma': [('Figma learning','https://help.figma.com/hc/en-us/categories/360002042553-Figma-Design','Documentation'),('Figma resource library','https://www.figma.com/resource-library/','Articles')]
}

# Expanded catalogue retains original program IDs for existing enrollments.
from expansion import TRACKS, EXTRA_RESOURCES
from urllib.parse import urlencode
for pid,title,icon,tag,description,skills,tasks in TRACKS:
 PROGRAMS.append(dict(id=pid,title=title,icon=icon,tag=tag,description=description,skills=skills,tasks=[t[0] for t in tasks]))
RESOURCES.update(EXTRA_RESOURCES)
for skill,resources in RESOURCES.items():
 if not any(t=='Video search' for _,_,t in resources):
  resources.append((skill+' beginner video search','https://www.youtube.com/results?'+urlencode({'search_query':skill+' beginner tutorial'}),'Video search'))
RESOURCES['Python'].insert(1,('Python exercises and examples','https://docs.python.org/3/tutorial/introduction.html','Documentation'))
RESOURCES['Java'].insert(1,('Java language basics','https://dev.java/learn/language-basics/','Documentation'))
